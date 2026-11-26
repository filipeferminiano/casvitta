"""Score runs: read the base, apply the gates, rank, and write one ProspectScore per prospect.

A run is one transaction for the scores; the run row itself is committed first ("running") and
marked "succeeded" or "failed" at the end, so a failed run never replaces the last good one: the
queue serves the newest succeeded run. Runs are idempotent (they only add a new run) and cheap to
repeat; the nightly job skips a second run on the same day unless forced.

A single-prospect rescore (Admin) ranks against the distributions stored with the newest
succeeded run and replaces that prospect's row in it.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.time import utcnow
from app.domains.prospecting import scoring
from app.domains.prospecting.enrichment import resolve
from app.domains.prospecting.events import CONTACT_TYPES, EventType, add_event
from app.domains.prospecting.files import fold
from app.domains.prospecting.models import (
    ConsentBasis,
    ConsentStatus,
    EnrichmentRecord,
    Prospect,
    ProspectChannel,
    ProspectConsent,
    ProspectContactPoint,
    ProspectCreciStatus,
    ProspectEvent,
    ProspectScore,
    ProspectStatus,
    Quadrant,
    ScoreRun,
    ScoreRunStatus,
)
from app.domains.staff.audit import Actor, record

log = get_logger(__name__)
TARGET_CITY = "sao paulo"


@dataclass(slots=True)
class Snapshot:
    """Everything scoring needs about one prospect, read in bulk."""

    prospect: Prospect
    has_email: bool = False
    has_mobile: bool = False
    has_landline: bool = False
    verified_contact: bool = False
    email_open: bool = False
    whatsapp_opt_in: bool = False
    facts: dict[str, Any] = field(default_factory=dict)
    events: list[scoring.ScoredEvent] = field(default_factory=list)
    touches: int = 0
    opted_out: bool = False


async def _snapshots(  # noqa: PLR0912
    session: AsyncSession, ids: list[uuid.UUID] | None = None
) -> list[Snapshot]:
    query = select(Prospect).where(Prospect.suppressed_at.is_(None))
    if ids is not None:
        query = query.where(Prospect.id.in_(ids))
    prospects = list((await session.execute(query)).scalars())
    by_id = {p.id: Snapshot(p) for p in prospects}
    if not by_id:
        return []
    keys = list(by_id)

    points = await session.execute(
        select(
            ProspectContactPoint.prospect_id,
            ProspectContactPoint.channel,
            ProspectContactPoint.masked,
            ProspectContactPoint.verified,
        ).where(ProspectContactPoint.prospect_id.in_(keys))
    )
    for pid, channel, masked, verified in points:
        snap = by_id[pid]
        snap.verified_contact |= verified
        if channel == ProspectChannel.EMAIL:
            snap.has_email = True
        else:
            # Masks keep the first digit after the area code: "(11) 9····-··42" is a mobile.
            mobile = masked.startswith("(") and masked[5:6] == "9"
            snap.has_mobile |= mobile
            snap.has_landline |= not mobile

    consents = await session.execute(
        select(ProspectConsent).where(ProspectConsent.prospect_id.in_(keys))
    )
    for consent in consents.scalars():
        snap = by_id[consent.prospect_id]
        granted = consent.status == ConsentStatus.GRANTED
        if consent.channel == ProspectChannel.EMAIL:
            snap.email_open = granted
        elif consent.channel == ProspectChannel.WHATSAPP:
            snap.whatsapp_opt_in = granted and consent.basis == ConsentBasis.OPT_IN

    records: dict[uuid.UUID, list[EnrichmentRecord]] = defaultdict(list)
    for rec in (
        await session.execute(
            select(EnrichmentRecord).where(EnrichmentRecord.prospect_id.in_(keys))
        )
    ).scalars():
        records[rec.prospect_id].append(rec)
    for pid, recs in records.items():
        by_id[pid].facts = resolve(recs)

    config = scoring.load_config()
    wanted = set(config.e1_points) | {t.value for t in CONTACT_TYPES} | {EventType.OPTED_OUT.value}
    events = await session.execute(
        select(ProspectEvent.prospect_id, ProspectEvent.type, ProspectEvent.created_at).where(
            ProspectEvent.prospect_id.in_(keys), ProspectEvent.type.in_(wanted)
        )
    )
    for pid, type_, at in events:
        snap = by_id[pid]
        if type_ in {t.value for t in CONTACT_TYPES}:
            snap.touches += 1
        elif type_ == EventType.OPTED_OUT.value:
            snap.opted_out = True
        else:
            snap.events.append(scoring.ScoredEvent(type_, at))
    return list(by_id.values())


def _gate(snap: Snapshot) -> str | None:
    p = snap.prospect
    in_sp = (p.city is not None and fold(p.city) == TARGET_CITY) or (
        p.city is None and bool(p.neighborhoods)
    )
    return scoring.gate(
        scoring.GateInput(
            # A pending CRECI (company from the Receita data, number not confirmed yet) is scored
            # so staff know whom to verify first; contacting still needs a confirmed number.
            creci_active=p.creci_status == ProspectCreciStatus.ACTIVE
            or (p.creci_number is None and p.creci_status == ProspectCreciStatus.UNKNOWN),
            in_sao_paulo=in_sp,
            has_contact_point=snap.has_email or snap.has_mobile or snap.has_landline,
            suppressed=p.suppressed_at is not None,
        )
    )


def _measured(snap: Snapshot, config: scoring.ScoreConfig) -> scoring.Measured:
    p = snap.prospect
    focus = {fold(n) for n in config.focus_neighborhoods}
    facts = snap.facts
    return scoring.Measured(
        active_listings=facts.get("active_listings"),
        focus_matches=sum(fold(n) in focus for n in p.neighborhoods) if p.neighborhoods else None,
        median_price_cents=facts.get("median_price_cents"),
        kind=p.kind,
        team_size=p.team_size,
        linked_to_agency=p.agency_prospect_id is not None,
        new_listings_30d=facts.get("new_listings_30d"),
        exclusive_share=facts.get("exclusive_share"),
    )


def display_values(snap: Snapshot, config: scoring.ScoreConfig) -> dict[str, Any]:
    """What was measured, as people read it (the screen formats it)."""
    p = snap.prospect
    focus = {fold(n) for n in config.focus_neighborhoods}
    facts = snap.facts
    return {
        "inventory": facts.get("active_listings"),
        "neighborhood_fit": [n for n in p.neighborhoods if fold(n) in focus]
        if p.neighborhoods
        else None,
        "segment_fit": facts.get("median_price_cents"),
        "scale": {
            "kind": p.kind.value,
            "team_size": p.team_size,
            "linked": p.agency_prospect_id is not None,
        },
        "velocity": facts.get("new_listings_30d"),
        "uniqueness": facts.get("exclusive_share"),
    }


def _e0_input(snap: Snapshot) -> scoring.E0Input:
    facts = snap.facts
    google = facts.get("google_business_profile")
    return scoring.E0Input(
        has_google_profile=bool(google.get("found")) if isinstance(google, dict) else None,
        instagram_followers=facts.get("instagram_followers"),
        has_website=True if facts.get("website") else None,
        has_email=snap.has_email,
        has_mobile=snap.has_mobile,
        has_landline=snap.has_landline,
        verified_contact=snap.verified_contact,
        email_open=snap.email_open,
        whatsapp_opt_in=snap.whatsapp_opt_in,
        registered_year=snap.prospect.registered_year,
        warm_path=bool(facts.get("warm_path")),
    )


def _score(  # noqa: PLR0917
    snap: Snapshot,
    raw: dict[str, float | None],
    distributions: dict[str, scoring.Distribution],
    parked: bool,
    now: datetime,
    config: scoring.ScoreConfig,
) -> dict[str, Any]:
    percentiles = {
        key: (round(distributions[key].percentile(value), 1) if value is not None else None)
        for key, value in raw.items()
    }
    p_result = scoring.potential(percentiles, config)
    shown = display_values(snap, config)
    components = {
        key: {**p_result.components[key], "measured": raw[key], "value": shown[key]}
        for key in scoring.P_COMPONENTS
    }
    inputs = scoring.e0_inputs(_e0_input(snap), now, config)
    e0 = scoring.e0_score(inputs, config)
    e1, e1_rows = scoring.e1_score(snap.events, now, config)
    e, alpha = scoring.engagement(e0, e1, snap.touches, snap.opted_out, config)
    insufficient = p_result.coverage < config.coverage_minimum
    computed: Quadrant | None
    if parked:
        computed = Quadrant.PARK
    elif insufficient:
        computed = None
    else:
        computed = scoring.quadrant(p_result.p, e, config)
    return {
        "p": p_result.p,
        "p_components": components,
        "coverage": p_result.coverage,
        "e0": e0,
        "e0_inputs": inputs,
        "e1": e1,
        "e1_events": e1_rows,
        "e": e,
        "blend_alpha": round(alpha, 4),
        "touches": snap.touches,
        "priority": scoring.priority(p_result.p, e),
        "quadrant": computed,
        "insufficient": insufficient and not parked,
        "parked_reason": "no_contact_point" if parked else None,
        "drivers": scoring.drivers(components, e1_rows),
        "scored_at": now,
        "_facts": snap.facts,
    }


def _apply(session: AsyncSession, snap: Snapshot, row: dict[str, Any], now: datetime) -> None:
    """Quadrant on the prospect (unless a person overrode it) and a timeline entry on change."""
    p = snap.prospect
    previous = p.quadrant
    p.quadrant = p.quadrant_override or row["quadrant"]
    p.last_scored_at = now
    if row["parked_reason"] and p.status == ProspectStatus.NEW:
        p.status = ProspectStatus.PARKED
    if previous != p.quadrant or row.get("_first"):
        add_event(
            session,
            p.id,
            EventType.SCORED,
            None,
            kind=None,
            p=round(row["p"]),
            e=round(row["e"]),
            quadrant=p.quadrant.value if p.quadrant else None,
            insufficient=row["insufficient"],
        )


async def run_scores(
    session: AsyncSession,
    *,
    trigger: str,
    actor: Actor | None = None,
    now: datetime | None = None,
) -> ScoreRun:
    config = scoring.load_config()
    now = now or utcnow()
    run = ScoreRun(
        model_version=config.model_version,
        weights=config.raw,
        thresholds={"p": config.p_threshold, "e": config.e_threshold},
        trigger=trigger,
        triggered_by_staff_id=actor.staff_id if actor else None,
        status=ScoreRunStatus.RUNNING,
        started_at=now,
    )
    session.add(run)
    await session.commit()
    run_id = run.id
    try:
        snapshots = await _snapshots(session)
        excluded: dict[str, int] = defaultdict(int)
        scored: list[tuple[Snapshot, bool]] = []
        for snap in snapshots:
            reason = _gate(snap)
            if reason in (None, "parked"):
                scored.append((snap, reason == "parked"))
            else:
                excluded[reason or ""] += 1
        raws = {
            snap.prospect.id: scoring.raw_components(_measured(snap, config), config)
            for snap, _ in scored
        }
        distributions = {
            key: scoring.Distribution.of(raw[key] for raw in raws.values())
            for key in scoring.P_COMPONENTS
        }
        already = set(
            (await session.execute(select(ProspectScore.prospect_id).distinct())).scalars()
        )
        for snap, parked in scored:
            row = _score(snap, raws[snap.prospect.id], distributions, parked, now, config)
            row["_first"] = snap.prospect.id not in already
            _apply(session, snap, row, now)
            session.add(
                ProspectScore(
                    prospect_id=snap.prospect.id,
                    run_id=run_id,
                    **{k: v for k, v in row.items() if not k.startswith("_")},
                )
            )
        run = await session.get(ScoreRun, run_id)  # type: ignore[assignment]
        run.distributions = {k: list(d.values) for k, d in distributions.items()}
        run.scored_count = len(scored)
        run.excluded = dict(excluded)
        run.status = ScoreRunStatus.SUCCEEDED
        run.finished_at = utcnow()
        if actor is not None:
            record(
                session,
                actor,
                "prospect_scores.run",
                "score_runs",
                run_id,
                trigger=trigger,
                scored=len(scored),
            )
        await session.commit()
    except Exception as exc:
        await session.rollback()
        log.exception("score_run_failed", run_id=str(run_id))
        failed = await session.get(ScoreRun, run_id)
        if failed is not None:
            failed.status = ScoreRunStatus.FAILED
            failed.error = type(exc).__name__
            failed.finished_at = utcnow()
            await session.commit()
        raise
    return run


async def current_run(session: AsyncSession) -> ScoreRun | None:
    return (
        await session.execute(
            select(ScoreRun)
            .where(ScoreRun.status == ScoreRunStatus.SUCCEEDED)
            .order_by(ScoreRun.finished_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def latest_run(session: AsyncSession) -> ScoreRun | None:
    return (
        await session.execute(select(ScoreRun).order_by(ScoreRun.started_at.desc()).limit(1))
    ).scalar_one_or_none()


async def rescore_one(
    session: AsyncSession, actor: Actor | None, prospect_id: uuid.UUID, *, via_claude: bool = False
) -> ProspectScore | None:
    """Admin: recompute one prospect against the newest succeeded run's base."""
    run = await current_run(session)
    if run is None:
        raise AppError("prospecting.no_score_run", status_code=409)
    snaps = await _snapshots(session, [prospect_id])
    if not snaps:
        prospect = await session.get(Prospect, prospect_id)
        if prospect is None:
            raise AppError("not_found", status_code=404)
        raise AppError("prospecting.suppressed", status_code=409)
    snap = snaps[0]
    config = scoring.load_config(run.model_version)
    now = utcnow()
    reason = _gate(snap)
    await session.execute(
        delete(ProspectScore).where(
            ProspectScore.run_id == run.id, ProspectScore.prospect_id == prospect_id
        )
    )
    if reason not in (None, "parked"):
        snap.prospect.quadrant = snap.prospect.quadrant_override
        if actor is not None:
            record(
                session,
                actor,
                "prospect.rescored",
                "prospects",
                prospect_id,
                excluded=reason,
                via_claude=via_claude,
            )
        await session.flush()
        return None
    distributions = {k: scoring.Distribution(tuple(v)) for k, v in run.distributions.items()}
    for key in scoring.P_COMPONENTS:
        distributions.setdefault(key, scoring.Distribution(()))
    raw = scoring.raw_components(_measured(snap, config), config)
    row = _score(snap, raw, distributions, reason == "parked", now, config)
    _apply(session, snap, row, now)
    score = ProspectScore(
        prospect_id=prospect_id,
        run_id=run.id,
        **{k: v for k, v in row.items() if not k.startswith("_")},
    )
    session.add(score)
    if actor is not None:
        record(
            session,
            actor,
            "prospect.rescored",
            "prospects",
            prospect_id,
            p=row["p"],
            e=row["e"],
            via_claude=via_claude,
        )
    await session.flush()
    return score
