"""Imports a crawl run's file into prospects (CLAUDE.md §8.5).

One run = one `scrape_runs` row. The file is read through the source's adapter
(app/integrations/scrapes), checked for degradation, then each row is:

1. skipped: outside São Paulo, not a real-estate business, permanently closed, a repeat inside
   the file, past the daily cap, or a suppressed phone (do-not-contact list);
2. matched surely, and its facts added to that prospect: the same Google place, the same phone
   (blind index) or the same website domain when only one business uses that domain;
3. sent to staff review (`scrape_matches`) when only the name looks like an existing prospect's
   in the same neighborhood: never merged automatically;
4. otherwise created as a new prospect with "CRECI pendente".

Facts are enrichment records with the run's id; phones are encrypted contact points. A raw file
is deleted after an ok import; degraded and failed runs keep it for the retention period.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import FieldCipher
from app.core.errors import AppError
from app.core.settings import Settings
from app.core.time import TZ, utcnow
from app.domains.prospecting.contacts import add_contact_point, contact_hash, normalize_phone
from app.domains.prospecting.enrichment import name_similarity
from app.domains.prospecting.events import EventType, add_event
from app.domains.prospecting.files import fold
from app.domains.prospecting.holdout import holdout_salt, is_holdout
from app.domains.prospecting.models import (
    CnpjCompany,
    EnrichmentRecord,
    EnrichmentReview,
    Prospect,
    ProspectChannel,
    ProspectContactPoint,
    ProspectCreciStatus,
    ProspectKind,
    ProspectStatus,
    ProspectSuppression,
    ScrapeMatch,
    ScrapeMatchDecision,
    ScrapeRun,
    ScrapeRunStatus,
)
from app.domains.staff.audit import Actor, record
from app.integrations.scrapes.port import ScrapedPlace, ScrapeFileError, ScrapeSourcePort

SOURCE_LABELS = {"google_maps": "Google Maps (varredura)"}
TARGET_CITY = "sao paulo"
# A category is ours when it names real-estate brokerage, and not building or condo services.
_OURS = ("imobiliari", "corretor", "corretora de imove", "imoveis", "consultor imobiliario")
_NOT_OURS = ("incorporador", "construtor", "loteador", "condominio", "material", "decoracao")
FILL_FIELDS = ("phone", "address", "category")
DEGRADED_DROP = 0.30  # §8.5: 30 points below the trailing average
HISTORY_RUNS = 10
MIN_ROWS_FOR_CHECK = 10
NAME_REVIEW_MIN = 0.6
RARE_TOKEN_MAX = 300  # a name token on more prospects than this does not pick candidates
SHARED_DOMAIN_LIMIT = 1  # a domain on two businesses is a franchise's or a platform's
BATCH = 500
# Hosts that are not the business's own site.
_NOT_OWN_SITE = (
    "instagram.com",
    "facebook.com",
    "wa.me",
    "whatsapp.com",
    "linktr.ee",
    "linkedin.com",
    "youtube.com",
    "tiktok.com",
    "google.com",
    "business.site",
    "sites.google.com",
    "wixsite.com",
    "blogspot.com",
    "zapimoveis.com.br",
    "vivareal.com.br",
    "olx.com.br",
    "imovelweb.com.br",
    "quintoandar.com.br",
)


# ---------------------------------------------------------------- pure helpers


def is_real_estate(place: ScrapedPlace) -> bool:
    text = fold(" ".join([place.category or "", *place.categories]))
    return any(t in text for t in _OURS) and not any(
        t in fold(place.category or "") for t in _NOT_OURS
    )


def kind_of(place: ScrapedPlace) -> ProspectKind:
    category = fold(place.category or "")
    return ProspectKind.PF if category.startswith("corretor") else ProspectKind.PJ


def site_domain(url: str | None) -> str | None:
    """The host of a business's own site ("https://www.cedro.com.br/x" -> "cedro.com.br")."""
    if not url:
        return None
    parts = urlsplit(url if "://" in url else f"https://{url}")
    host = (parts.hostname or "").lower().removeprefix("www.")
    if "." not in host or any(host == h or host.endswith(f".{h}") for h in _NOT_OWN_SITE):
        return None
    return host


def site_is_whole_domain(url: str | None) -> bool:
    """A site on its own domain, not a page inside a franchise's ("remax.com.br/square")."""
    if not url:
        return False
    path = urlsplit(url if "://" in url else f"https://{url}").path.strip("/")
    return path in {"", "index.html", "index.php", "home", "inicio"}


def fill_rates(places: list[ScrapedPlace]) -> dict[str, float]:
    if not places:
        return dict.fromkeys(FILL_FIELDS, 0.0)
    total = len(places)
    return {
        "phone": round(sum(bool(p.phone) for p in places) / total, 3),
        "address": round(sum(bool(p.street or p.neighborhood) for p in places) / total, 3),
        "category": round(sum(bool(p.category) for p in places) / total, 3),
    }


def degradation(rates: dict[str, float], history: list[dict[str, float]], rows: int) -> str | None:
    """Why a run looks broken, or None. The kit can fail silently into name-and-link rows."""
    if rows < MIN_ROWS_FOR_CHECK:
        return None
    if all(rates.get(k, 0.0) == 0.0 for k in FILL_FIELDS):
        return "sem telefone, endereço e categoria em nenhuma linha"
    for key in FILL_FIELDS:
        past = [h[key] for h in history if key in h]
        if past:
            average = sum(past) / len(past)
            if average - rates.get(key, 0.0) > DEGRADED_DROP:
                return f"{key}: {rates.get(key, 0.0):.0%} contra média de {average:.0%}"
    return None


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _tokens(name: str) -> set[str]:
    noise = {"imoveis", "imobiliaria", "corretor", "corretora", "de", "e", "consultoria", "ltda"}
    return {t for t in fold(name).split() if t not in noise and len(t) > 2}


# ---------------------------------------------------------------- what the run knows


@dataclass(slots=True)
class Index:
    """What the base already has, loaded once per run (whole columns, no per-row queries)."""

    by_place: dict[str, uuid.UUID] = field(default_factory=dict)
    by_phone: dict[str, set[uuid.UUID]] = field(default_factory=lambda: defaultdict(set))
    by_domain: dict[str, set[uuid.UUID]] = field(default_factory=lambda: defaultdict(set))
    by_token: dict[str, set[uuid.UUID]] = field(default_factory=lambda: defaultdict(set))
    prospects: dict[uuid.UUID, tuple[str, frozenset[str], bool]] = field(default_factory=dict)
    suppressed: set[str] = field(default_factory=set)

    def add_prospect(
        self, pid: uuid.UUID, name: str, hoods: Iterable[str], suppressed: bool
    ) -> None:
        self.prospects[pid] = (name, frozenset(fold(h) for h in hoods), suppressed)
        for token in _tokens(name):
            self.by_token[token].add(pid)


async def load_index(session: AsyncSession) -> Index:
    index = Index()
    rows = await session.execute(
        select(Prospect.id, Prospect.name, Prospect.neighborhoods, Prospect.suppressed_at)
    )
    for pid, name, hoods, suppressed_at in rows:
        index.add_prospect(pid, name, hoods or [], suppressed_at is not None)
    points = await session.execute(
        select(ProspectContactPoint.value_hash, ProspectContactPoint.prospect_id).where(
            ProspectContactPoint.channel.in_([ProspectChannel.PHONE, ProspectChannel.WHATSAPP])
        )
    )
    for value_hash, pid in points:
        index.by_phone[value_hash].add(pid)
    facts = await session.execute(
        select(EnrichmentRecord.prospect_id, EnrichmentRecord.field, EnrichmentRecord.value).where(
            EnrichmentRecord.field.in_(["website", "google_business_profile"]),
            EnrichmentRecord.review_status != EnrichmentReview.REJECTED,
        )
    )
    for pid, name, value in facts:
        if name == "website" and isinstance(value, str) and (domain := site_domain(value)):
            index.by_domain[domain].add(pid)
        elif (
            name == "google_business_profile" and isinstance(value, dict) and value.get("place_id")
        ):
            index.by_place[str(value["place_id"])] = pid
    companies = await session.execute(
        select(Prospect.id, CnpjCompany.email_domain)
        .join(CnpjCompany, CnpjCompany.cnpj == Prospect.cnpj)
        .where(CnpjCompany.email_domain.is_not(None))
    )
    for pid, domain in companies:
        if domain:
            index.by_domain[domain].add(pid)
    hashes = await session.execute(
        select(ProspectSuppression.value_hash).where(ProspectSuppression.value_hash.is_not(None))
    )
    index.suppressed = {h for h in hashes.scalars() if h}
    return index


@dataclass(frozen=True, slots=True)
class Prepared:
    place: ScrapedPlace
    phone: str | None  # E.164
    phone_hash: str | None
    domain: str | None  # usable for matching and for the website record
    domain_display: str | None


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: str  # created, matched, review, or a skip reason
    prospect_id: uuid.UUID | None = None
    confidence: float = 0.0
    reason: str | None = None


def decide(item: Prepared, index: Index) -> Decision:  # noqa: PLR0911, PLR0912 - a ladder
    """Where one row goes. Pure over the index."""
    place = item.place
    if item.phone_hash and item.phone_hash in index.suppressed:
        return Decision("suppressed")
    if place.place_id and (pid := index.by_place.get(place.place_id)):
        return Decision("matched", pid, 1.0, "place_id")
    if item.phone_hash:
        owners = index.by_phone.get(item.phone_hash, set())
        if len(owners) == 1:
            return Decision("matched", next(iter(owners)), 0.95, "phone")
        if len(owners) > 1:
            return Decision("review", min(owners), 0.7, "phone_shared")
    if item.domain:
        owners = index.by_domain.get(item.domain, set())
        if len(owners) == 1:
            return Decision("matched", next(iter(owners)), 0.9, "domain")
    best: tuple[float, uuid.UUID] | None = None
    hood = fold(place.neighborhood or "")
    candidates: set[uuid.UUID] = set()
    for token in _tokens(place.name):
        owners = index.by_token.get(token, set())
        if len(owners) <= RARE_TOKEN_MAX:
            candidates |= owners
    for pid in candidates:
        name, hoods, _ = index.prospects[pid]
        if hoods and hood and hood not in hoods:
            continue
        score = name_similarity(place.name, name)
        if score >= NAME_REVIEW_MIN and (best is None or score > best[0]):
            best = (score, pid)
    if best is not None:
        return Decision("review", best[1], best[0], "name_neighborhood")
    return Decision("created")


# ---------------------------------------------------------------- writing


def _profile(place: ScrapedPlace, domain_display: str | None) -> dict[str, Any]:
    return {
        "found": True,
        "place_id": place.place_id,
        "category": place.category,
        "rating": place.rating,
        "review_count": place.review_count,
        "website": domain_display,
        "neighborhood": place.neighborhood,
    }


def _facts(  # noqa: PLR0917
    session: AsyncSession,
    run: ScrapeRun,
    prospect_id: uuid.UUID,
    item: Prepared,
    confidence: float,
    now: datetime,
) -> None:
    label = SOURCE_LABELS.get(run.source, run.source)
    values: list[tuple[str, Any, float]] = [
        ("google_business_profile", _profile(item.place, item.domain_display), confidence)
    ]
    if item.domain:
        values.append(("website", item.domain, min(confidence, 0.8)))
    for name, value, conf in values:
        session.add(
            EnrichmentRecord(
                prospect_id=prospect_id,
                source=run.source,
                source_label=label,
                field=name,
                value=value,
                confidence=conf,
                collected_at=now,
                review_status=EnrichmentReview.AUTO,
                scrape_run_id=run.id,
            )
        )


async def _attach(  # noqa: PLR0917
    session: AsyncSession,
    cipher: FieldCipher,
    run: ScrapeRun,
    prospect_id: uuid.UUID,
    item: Prepared,
    confidence: float,
    now: datetime,
) -> None:
    _facts(session, run, prospect_id, item, confidence, now)
    if item.phone:
        await add_contact_point(
            session,
            cipher,
            prospect_id,
            ProspectChannel.PHONE,
            item.phone,
            source=f"{run.source}:{run.id}",
            confidence=min(confidence, 0.9),
        )
    prospect = await session.get(Prospect, prospect_id)
    if prospect is not None and item.place.neighborhood and not prospect.neighborhoods:
        prospect.neighborhoods = [item.place.neighborhood]
    add_event(
        session, prospect_id, EventType.MERGED, None, source=SOURCE_LABELS.get(run.source, "")
    )


async def _create(  # noqa: PLR0917
    session: AsyncSession,
    cipher: FieldCipher,
    run: ScrapeRun,
    item: Prepared,
    salt: str,
    now: datetime,
) -> uuid.UUID:
    place = item.place
    prospect_id = uuid.uuid4()
    session.add(
        Prospect(
            id=prospect_id,
            kind=kind_of(place),
            name=place.name[:200],
            creci_uf="SP",
            creci_number=None,
            creci_status=ProspectCreciStatus.UNKNOWN,
            city="São Paulo",
            neighborhoods=[place.neighborhood] if place.neighborhood else [],
            status=ProspectStatus.NEW if item.phone else ProspectStatus.PARKED,
            holdout=is_holdout(prospect_id, salt),
        )
    )
    await session.flush()
    _facts(session, run, prospect_id, item, 0.95, now)
    if item.phone:
        await add_contact_point(
            session,
            cipher,
            prospect_id,
            ProspectChannel.PHONE,
            item.phone,
            source=f"{run.source}:{run.id}",
            confidence=0.9,
            primary=True,
        )
    add_event(
        session, prospect_id, EventType.IMPORTED, None, source=SOURCE_LABELS.get(run.source, "")
    )
    return prospect_id


def prepare(places: list[ScrapedPlace], cipher: FieldCipher) -> tuple[list[Prepared], Counter[str]]:
    """Normalizes rows and drops the ones that never enter (with a count per reason)."""
    skipped: Counter[str] = Counter()
    domains = Counter(d for p in places if (d := site_domain(p.website)))
    seen_places: set[str] = set()
    seen_phones: set[str] = set()
    kept: list[Prepared] = []
    for place in places:
        if fold(place.city or "") != TARGET_CITY:
            skipped["outside_sp"] += 1
            continue
        if not is_real_estate(place):
            skipped["off_category"] += 1
            continue
        if place.permanently_closed:
            skipped["closed"] += 1
            continue
        phone = normalize_phone(place.phone or "")
        phone_hash = contact_hash(cipher, ProspectChannel.PHONE, phone) if phone else None
        if (place.place_id and place.place_id in seen_places) or (
            phone_hash and phone_hash in seen_phones
        ):
            skipped["duplicate_in_file"] += 1
            continue
        if place.place_id:
            seen_places.add(place.place_id)
        if phone_hash:
            seen_phones.add(phone_hash)
        domain = site_domain(place.website)
        own = (
            domain
            if domain
            and domains[domain] <= SHARED_DOMAIN_LIMIT
            and site_is_whole_domain(place.website)
            else None
        )
        kept.append(Prepared(place, phone, phone_hash, own, domain))
    return kept, skipped


async def _imported_today(session: AsyncSession, source: str) -> int:
    start = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    total = await session.scalar(
        select(
            func.coalesce(
                func.sum(ScrapeRun.rows_created + ScrapeRun.rows_matched + ScrapeRun.rows_review),
                0,
            )
        ).where(ScrapeRun.source == source, ScrapeRun.started_at >= start)
    )
    return int(total or 0)


async def _history(session: AsyncSession, source: str) -> list[dict[str, float]]:
    rows = await session.execute(
        select(ScrapeRun.fill_rates)
        .where(ScrapeRun.source == source, ScrapeRun.status == ScrapeRunStatus.OK)
        .order_by(ScrapeRun.started_at.desc())
        .limit(HISTORY_RUNS)
    )
    return [r for (r,) in rows if r]


@dataclass(frozen=True, slots=True)
class RunMeta:
    operator: str
    query: str | None = None
    area: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    tool_version: str | None = None
    kit_job_id: str | None = None


async def import_file(  # noqa: PLR0912, PLR0915, PLR0917 - one pass, steps in order
    session: AsyncSession,
    cipher: FieldCipher,
    settings: Settings,
    adapter: ScrapeSourcePort,
    path: Path,
    meta: RunMeta,
    *,
    delete_file: bool = True,
) -> ScrapeRun:
    now = utcnow()
    run = ScrapeRun(
        id=uuid.uuid4(),
        source=adapter.source,
        tool=adapter.tool,
        tool_version=meta.tool_version,
        query=meta.query,
        area=meta.area,
        parameters=meta.parameters,
        operator=meta.operator,
        kit_job_id=meta.kit_job_id,
        file_name=path.name,
        file_sha256=file_sha256(path) if _is_file(path) else None,
        legal_basis=settings.scrape_legal_basis,
        status=ScrapeRunStatus.RUNNING,
        started_at=now,
        outcomes={},
        fill_rates={},
    )
    session.add(run)
    await session.flush()
    try:
        places = list(adapter.read(path))
    except ScrapeFileError as exc:
        run.status = ScrapeRunStatus.FAILED
        run.error = str(exc)[:300]
        run.finished_at = utcnow()
        await session.commit()
        return run
    run.rows_read = len(places)
    run.fill_rates = fill_rates(places)
    reason = degradation(run.fill_rates, await _history(session, run.source), len(places))
    if reason:
        run.status = ScrapeRunStatus.DEGRADED
        run.error = reason[:300]
        run.finished_at = utcnow()
        await session.commit()
        return run

    kept, outcomes = prepare(places, cipher)
    room = max(settings.scrape_maps_daily_cap - await _imported_today(session, run.source), 0)
    if len(kept) > room:
        outcomes["daily_cap"] += len(kept) - room
        kept = kept[:room]
    index = await load_index(session)
    salt = await holdout_salt(session)
    for count, item in enumerate(kept, start=1):
        decision = decide(item, index)
        outcomes[decision.outcome] += 1
        if decision.outcome == "created":
            pid = await _create(session, cipher, run, item, salt, now)
            index.add_prospect(pid, item.place.name, [item.place.neighborhood or ""], False)
            if item.phone_hash:
                index.by_phone[item.phone_hash].add(pid)
            if item.place.place_id:
                index.by_place[item.place.place_id] = pid
        elif decision.outcome == "matched" and decision.prospect_id is not None:
            if index.prospects.get(decision.prospect_id, ("", frozenset(), False))[2]:
                outcomes["matched"] -= 1
                outcomes["suppressed"] += 1
                continue
            await _attach(
                session, cipher, run, decision.prospect_id, item, decision.confidence, now
            )
            if item.place.place_id:
                index.by_place[item.place.place_id] = decision.prospect_id
        elif decision.outcome == "review":
            session.add(
                ScrapeMatch(
                    run_id=run.id,
                    line=item.place.line,
                    name=item.place.name[:200],
                    neighborhood=item.place.neighborhood,
                    place_ciphertext=cipher.encrypt(json.dumps(dataclasses.asdict(item.place))),
                    candidate_prospect_id=decision.prospect_id,
                    confidence=decision.confidence,
                    reason=decision.reason or "",
                    created_at=now,
                )
            )
        if count % BATCH == 0:
            await session.flush()
    run.outcomes = {k: v for k, v in outcomes.items() if v}
    run.rows_created = outcomes["created"]
    run.rows_matched = outcomes["matched"]
    run.rows_review = outcomes["review"]
    run.rows_skipped = run.rows_read - run.rows_created - run.rows_matched - run.rows_review
    run.status = ScrapeRunStatus.OK
    run.finished_at = utcnow()
    await session.commit()
    if delete_file and _is_file(path):
        _delete(path)
        run.file_deleted_at = utcnow()
        await session.commit()
    return run


# ---------------------------------------------------------------- staff review


class ScrapeRunOut(BaseModel):
    id: uuid.UUID
    source: str
    source_label: str
    tool: str
    tool_version: str | None
    query: str | None
    area: str | None
    operator: str
    status: ScrapeRunStatus
    error: str | None
    rows_read: int
    rows_created: int
    rows_matched: int
    rows_review: int
    rows_skipped: int
    outcomes: dict[str, int]
    fill_rates: dict[str, float]
    pending_review: int
    started_at: datetime
    finished_at: datetime | None
    file_deleted_at: datetime | None


class ScrapeMatchOut(BaseModel):
    id: uuid.UUID
    run_id: uuid.UUID
    name: str
    neighborhood: str | None
    category: str | None
    phone_masked: str | None
    website: str | None
    candidate_prospect_id: uuid.UUID | None
    candidate_name: str | None
    candidate_neighborhoods: list[str]
    confidence: float
    reason: str


class ScrapeDecisionIn(BaseModel):
    decision: ScrapeMatchDecision


async def list_runs(session: AsyncSession, limit: int = 50) -> list[ScrapeRunOut]:
    pending = (
        select(ScrapeMatch.run_id, func.count().label("n"))
        .where(ScrapeMatch.decision.is_(None))
        .group_by(ScrapeMatch.run_id)
        .subquery()
    )
    rows = await session.execute(
        select(ScrapeRun, func.coalesce(pending.c.n, 0))
        .outerjoin(pending, pending.c.run_id == ScrapeRun.id)
        .order_by(ScrapeRun.started_at.desc())
        .limit(limit)
    )
    return [
        ScrapeRunOut(
            id=r.id,
            source=r.source,
            source_label=SOURCE_LABELS.get(r.source, r.source),
            tool=r.tool,
            tool_version=r.tool_version,
            query=r.query,
            area=r.area,
            operator=r.operator,
            status=r.status,
            error=r.error,
            rows_read=r.rows_read,
            rows_created=r.rows_created,
            rows_matched=r.rows_matched,
            rows_review=r.rows_review,
            rows_skipped=r.rows_skipped,
            outcomes=r.outcomes or {},
            fill_rates=r.fill_rates or {},
            pending_review=int(n),
            started_at=r.started_at,
            finished_at=r.finished_at,
            file_deleted_at=r.file_deleted_at,
        )
        for r, n in rows
    ]


def _place(cipher: FieldCipher, match: ScrapeMatch) -> ScrapedPlace:
    data = json.loads(cipher.decrypt(match.place_ciphertext))
    data["categories"] = tuple(data.get("categories") or ())
    return ScrapedPlace(**data)


async def pending_matches(
    session: AsyncSession, cipher: FieldCipher, run_id: uuid.UUID | None = None, limit: int = 50
) -> list[ScrapeMatchOut]:
    from app.domains.prospecting.contacts import mask  # noqa: PLC0415

    query = (
        select(ScrapeMatch, Prospect)
        .outerjoin(Prospect, Prospect.id == ScrapeMatch.candidate_prospect_id)
        .where(ScrapeMatch.decision.is_(None))
        .order_by(ScrapeMatch.confidence.desc(), ScrapeMatch.created_at)
        .limit(limit)
    )
    if run_id is not None:
        query = query.where(ScrapeMatch.run_id == run_id)
    out: list[ScrapeMatchOut] = []
    for match, candidate in await session.execute(query):
        place = _place(cipher, match)
        phone = normalize_phone(place.phone or "")
        out.append(
            ScrapeMatchOut(
                id=match.id,
                run_id=match.run_id,
                name=match.name,
                neighborhood=match.neighborhood,
                category=place.category,
                phone_masked=mask(ProspectChannel.PHONE, phone) if phone else None,
                website=site_domain(place.website),
                candidate_prospect_id=match.candidate_prospect_id,
                candidate_name=candidate.name if candidate else None,
                candidate_neighborhoods=list(candidate.neighborhoods or []) if candidate else [],
                confidence=match.confidence,
                reason=match.reason,
            )
        )
    return out


async def resolve_match(
    session: AsyncSession,
    cipher: FieldCipher,
    match_id: uuid.UUID,
    decision: ScrapeMatchDecision,
    actor: Actor,
) -> None:
    match = await session.get(ScrapeMatch, match_id)
    if match is None:
        raise AppError("not_found", status_code=404)
    if match.decision is not None:
        raise AppError("prospecting.scrape_match_decided", status_code=409)
    run = await session.get(ScrapeRun, match.run_id)
    if run is None:
        raise AppError("not_found", status_code=404)
    now = utcnow()
    if decision != ScrapeMatchDecision.IGNORE:
        place = _place(cipher, match)
        kept, _ = prepare([place], cipher)
        item = kept[0] if kept else Prepared(place, None, None, None, None)
        if decision == ScrapeMatchDecision.SAME:
            if match.candidate_prospect_id is None:
                raise AppError("prospecting.scrape_match_no_candidate", status_code=409)
            await _attach(session, cipher, run, match.candidate_prospect_id, item, 0.9, now)
            match.prospect_id = match.candidate_prospect_id
        else:
            match.prospect_id = await _create(
                session, cipher, run, item, await holdout_salt(session), now
            )
    match.decision = decision
    match.decided_by_staff_id = actor.staff_id
    match.decided_at = now
    match.place_ciphertext = b""
    record(
        session,
        actor,
        "prospecting.scrape_match_decided",
        "scrape_match",
        match.id,
        decision=decision.value,
        prospect_id=str(match.prospect_id) if match.prospect_id else None,
    )
    await session.commit()


# ---------------------------------------------------------------- retention


def in_scrape_dir(settings: Settings, name: str) -> Path:
    """The file with this name inside SCRAPE_DIR (a path elsewhere is never read)."""
    return Path(settings.scrape_dir).resolve() / Path(name).name


def _is_file(path: Path) -> bool:
    return path.is_file()


def _delete(path: Path) -> None:
    path.unlink(missing_ok=True)


def _old_files(folder: Path, cutoff: float) -> list[Path]:
    if not folder.is_dir():
        return []
    return [
        p
        for p in folder.iterdir()
        if p.is_file() and p.suffix in {".csv", ".json"} and p.stat().st_mtime < cutoff
    ]


async def purge_files(session: AsyncSession, settings: Settings, folder: Path) -> int:
    """Deletes raw files older than the retention period and records it on their runs."""
    cutoff = (utcnow() - timedelta(days=settings.scrape_retention_days)).timestamp()
    old = _old_files(folder, cutoff)
    for path in old:
        _delete(path)
        runs = await session.execute(
            select(ScrapeRun).where(
                ScrapeRun.file_name == path.name, ScrapeRun.file_deleted_at.is_(None)
            )
        )
        for run in runs.scalars():
            run.file_deleted_at = utcnow()
    await session.commit()
    return len(old)
