"""Enrichment: facts about a prospect from permitted sources, each with a confidence.

Sources in use (legal review 25/11/2026, see docs/integrations/meta.md for messaging):
- Receita Federal CNPJ open data, loaded into cnpj_companies (public registry; exact CNPJ match).
- Google Places through the official API: only the place_id is stored (Google's terms).
- Manual entry by staff, for everything else: CRECI-SP verification (no documented, permitted
  automated lookup exists), portal listing counts (ZAP, Viva Real, OLX, QuintoAndar, Imovelweb:
  no scraping until legal approves a source), Instagram, LinkedIn, website, warm path.

Scoring uses a record when a person confirmed it, or when it came in automatically with
confidence >= 0.70. Below that it waits in "correspondências para revisar"; "Não é esta pessoa"
rejects it for good. The newest usable record per field wins; listing counts take the highest
usable count across sources (portals repeat the same listings).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import utcnow
from app.domains.prospecting.creci import parse_creci
from app.domains.prospecting.events import EventType, add_event
from app.domains.prospecting.files import fold
from app.domains.prospecting.models import (
    CnpjCompany,
    EnrichmentRecord,
    EnrichmentReview,
    Prospect,
    ProspectKind,
    Quadrant,
)
from app.domains.staff.audit import Actor, record
from app.integrations.places.port import PlacesPort

REVIEW_THRESHOLD = 0.70
PLACES_QUADRANTS = frozenset({Quadrant.CLOSE_NOW, Quadrant.WIN_ATTENTION})

# Fields staff can enter by hand, with their value type.
ManualField = Literal[
    "active_listings",
    "new_listings_30d",
    "median_price_cents",
    "exclusive_share",
    "instagram_followers",
    "website",
    "linkedin",
    "warm_path",
    "creci_status",
    "creci_number",  # typed by staff after checking CRECI-SP: becomes the prospect's CRECI
]
INT_FIELDS = {"active_listings", "new_listings_30d", "median_price_cents", "instagram_followers"}


@dataclass(frozen=True, slots=True)
class Fact:
    field: str
    value: Any
    confidence: float
    source_label: str | None = None


class Source(Protocol):
    name: str

    async def collect(self, session: AsyncSession, prospect: Prospect) -> list[Fact]: ...


class ReceitaCnpj:
    """Exact CNPJ match in the Receita open-data table."""

    name = "receita"

    async def collect(self, session: AsyncSession, prospect: Prospect) -> list[Fact]:
        if not prospect.cnpj:
            return []
        company = await session.get(CnpjCompany, prospect.cnpj)
        if company is None:
            return [Fact("company", {"found": False}, 1.0, "Receita (CNPJ)")]
        return [
            Fact(
                "company",
                {
                    "found": True,
                    "legal_name": company.legal_name,
                    "trade_name": company.trade_name,
                    "status": company.registration_status,
                    "opened_year": company.opened_on.year if company.opened_on else None,
                    "cnae": company.cnae,
                },
                0.99,
                "Receita (CNPJ)",
            )
        ]


def name_similarity(a: str, b: str) -> float:
    """Token overlap of the folded names, ignoring trade words. 0-1."""
    noise = {"imoveis", "imobiliaria", "corretor", "corretora", "de", "e", "consultoria", "ltda"}
    left = {t for t in fold(a).split() if t not in noise}
    right = {t for t in fold(b).split() if t not in noise}
    if not left or not right:
        return 0.0
    return round(len(left & right) / len(left | right), 2)


class GoogleProfile:
    """Google Business Profile through the official Places API: keeps the place_id only."""

    name = "places"

    def __init__(self, places: PlacesPort) -> None:
        self._places = places

    async def collect(self, session: AsyncSession, prospect: Prospect) -> list[Fact]:
        query = f"{prospect.name} corretor de imóveis São Paulo"
        candidates = await self._places.search(query)
        if not candidates:
            return [Fact("google_business_profile", {"found": False}, 1.0, "Google")]
        best = max(candidates, key=lambda c: name_similarity(prospect.name, c.display_name))
        confidence = name_similarity(prospect.name, best.display_name)
        return [
            Fact(
                "google_business_profile",
                {"found": True, "place_id": best.place_id},
                max(confidence, 0.3),
                "Google",
            )
        ]


def sources_for(prospect: Prospect, places: PlacesPort | None) -> list[Source]:
    chosen: list[Source] = [ReceitaCnpj()]
    if places is not None and prospect.quadrant in PLACES_QUADRANTS:
        chosen.append(GoogleProfile(places))
    return chosen


async def enrich(
    session: AsyncSession,
    prospect: Prospect,
    sources: list[Source],
    now: datetime | None = None,
) -> int:
    """Collects from each source and appends records. Returns how many it added."""
    now = now or utcnow()
    added = 0
    used: list[str] = []
    for source in sources:
        facts = await source.collect(session, prospect)
        for fact in facts:
            session.add(
                EnrichmentRecord(
                    prospect_id=prospect.id,
                    source=source.name,
                    source_label=fact.source_label,
                    field=fact.field,
                    value=fact.value,
                    confidence=fact.confidence,
                    collected_at=now,
                    review_status=EnrichmentReview.AUTO,
                )
            )
            added += 1
        if facts:
            used.append(source.name)
    add_event(session, prospect.id, EventType.ENRICHED, None, sources=used, records=added)
    return added


# ------------------------------------------------------------------ what scoring may use


def usable(record: EnrichmentRecord) -> bool:
    if record.review_status == EnrichmentReview.REJECTED:
        return False
    return (
        record.review_status == EnrichmentReview.CONFIRMED or record.confidence >= REVIEW_THRESHOLD
    )


def needs_review(record: EnrichmentRecord) -> bool:
    return record.review_status == EnrichmentReview.AUTO and record.confidence < REVIEW_THRESHOLD


def resolve(records: list[EnrichmentRecord]) -> dict[str, Any]:
    """field -> value from the usable records of one prospect."""
    out: dict[str, Any] = {}
    newest: dict[str, datetime] = {}
    for rec in records:
        if not usable(rec):
            continue
        if rec.field == "active_listings":
            out[rec.field] = max(int(rec.value), int(out.get(rec.field, 0)))
            continue
        if rec.field not in newest or rec.collected_at > newest[rec.field]:
            newest[rec.field] = rec.collected_at
            out[rec.field] = rec.value
    return out


# ------------------------------------------------------------------ staff actions


class ManualFactIn(BaseModel):
    field: ManualField
    value: int | float | str | bool | dict[str, Any]
    source_label: str = Field(min_length=2, max_length=80)  # "ZAP (contagem manual)"

    @model_validator(mode="after")
    def _shape(self) -> ManualFactIn:
        v = self.value
        if self.field in INT_FIELDS and (isinstance(v, bool) or not isinstance(v, int) or v < 0):
            raise ValueError("field.invalid_number")
        if self.field == "exclusive_share" and not (
            isinstance(v, int | float) and not isinstance(v, bool) and 0 <= v <= 1
        ):
            raise ValueError("field.invalid_number")
        if self.field == "warm_path" and not isinstance(v, bool):
            raise ValueError("field.invalid")
        if self.field in {"website", "linkedin"} and not (
            isinstance(v, str) and 3 <= len(v) <= 300
        ):
            raise ValueError("field.invalid")
        if self.field == "creci_number":
            parsed = parse_creci(v) if isinstance(v, str) else None
            if parsed is None or parsed.uf not in {None, "SP"}:
                raise ValueError("field.invalid")
            self.value = parsed.number
        if self.field == "creci_status" and not (
            isinstance(v, dict)
            and v.get("status") in {"active", "inactive", "suspended", "cancelled"}
        ):
            raise ValueError("field.invalid")
        return self


async def add_manual(
    session: AsyncSession, actor: Actor, prospect_id: uuid.UUID, fact: ManualFactIn
) -> EnrichmentRecord:
    prospect = await session.get(Prospect, prospect_id)
    if prospect is None:
        raise AppError("not_found", status_code=404)
    now = utcnow()
    is_number = fact.field == "creci_number"
    rec = EnrichmentRecord(
        prospect_id=prospect.id,
        source="creci_manual" if fact.field in {"creci_status", "creci_number"} else "manual",
        source_label=fact.source_label,
        field="creci_candidate" if is_number else fact.field,
        value={"found": True, "number": fact.value, "url": None, "snippet": None}
        if is_number
        else fact.value,
        confidence=1.0,
        collected_at=now,
        review_status=EnrichmentReview.CONFIRMED,
        reviewed_by_staff_id=actor.staff_id,
        reviewed_at=now,
        created_by_staff_id=actor.staff_id,
    )
    if is_number:
        await _confirm_creci(session, actor, prospect.id, rec)
    session.add(rec)
    if fact.field == "creci_status" and isinstance(fact.value, dict):
        from app.domains.prospecting.models import ProspectCreciStatus  # noqa: PLC0415

        prospect.creci_status = ProspectCreciStatus(fact.value["status"])
    record(
        session,
        actor,
        "prospect.enrichment_added",
        "prospects",
        prospect.id,
        field=fact.field,
        source=fact.source_label,
    )
    await session.flush()
    return rec


async def review(
    session: AsyncSession,
    actor: Actor,
    prospect_id: uuid.UUID,
    record_id: uuid.UUID,
    decision: Literal["confirmed", "rejected"],
) -> EnrichmentRecord:
    rec = await session.get(EnrichmentRecord, record_id)
    if rec is None or rec.prospect_id != prospect_id:
        raise AppError("not_found", status_code=404)
    if decision == "confirmed" and rec.field == "creci_candidate":
        await _confirm_creci(session, actor, prospect_id, rec)
    rec.review_status = EnrichmentReview(decision)
    rec.reviewed_by_staff_id = actor.staff_id
    rec.reviewed_at = utcnow()
    record(
        session,
        actor,
        f"prospect.enrichment_{decision}",
        "prospects",
        prospect_id,
        field=rec.field,
        source=rec.source_label or rec.source,
    )
    await session.flush()
    return rec


async def _confirm_creci(
    session: AsyncSession, actor: Actor, prospect_id: uuid.UUID, rec: EnrichmentRecord
) -> None:
    """Staff checked the number on CRECI-SP's public search: it becomes the prospect's CRECI."""
    from app.domains.prospecting.models import ProspectCreciStatus  # noqa: PLC0415

    value = rec.value if isinstance(rec.value, dict) else {}
    number = value.get("number")
    prospect = await session.get(Prospect, prospect_id, with_for_update=True)
    if prospect is None or not isinstance(number, str):
        raise AppError("not_found", status_code=404)
    if prospect.creci_number not in (None, number):
        raise AppError("prospecting.creci_already_set", status_code=409)
    taken = (
        await session.execute(
            select(Prospect.id).where(
                Prospect.creci_uf == prospect.creci_uf,
                Prospect.creci_number == number,
                Prospect.id != prospect.id,
            )
        )
    ).scalar_one_or_none()
    if taken is not None:
        raise AppError("prospecting.creci_taken", status_code=409)
    prospect.creci_number = number
    prospect.creci_status = ProspectCreciStatus.ACTIVE
    add_event(
        session,
        prospect.id,
        EventType.CRECI_CONFIRMED,
        actor,
        number=number,
        source_url=value.get("url"),
    )
    record(
        session,
        actor,
        "prospect.creci_confirmed",
        "prospects",
        prospect.id,
        number=number,
        source=value.get("url"),
    )


async def records_for(session: AsyncSession, prospect_id: uuid.UUID) -> list[EnrichmentRecord]:
    return list(
        (
            await session.execute(
                select(EnrichmentRecord)
                .where(EnrichmentRecord.prospect_id == prospect_id)
                .order_by(EnrichmentRecord.collected_at.desc())
            )
        ).scalars()
    )


def is_agency(prospect: Prospect) -> bool:
    return prospect.kind == ProspectKind.PJ
