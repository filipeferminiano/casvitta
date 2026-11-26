"""BO18 · Corretor 360: one prospect with its score breakdown, enrichment, timeline, tasks, notes
and the region's inventory gap. Opening it is audited (a staff read of personal data, rule 8);
contact points are masked here too.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.tenancy import cross_tenant
from app.domains.listings.models import Channel, Listing, ListingStatus
from app.domains.properties.models import Property
from app.domains.prospecting import scorer
from app.domains.prospecting.creci import display_creci
from app.domains.prospecting.enrichment import needs_review, records_for, usable
from app.domains.prospecting.models import (
    ActorType,
    ConsentBasis,
    ConsentSource,
    ConsentStatus,
    EnrichmentReview,
    Prospect,
    ProspectChannel,
    ProspectConsent,
    ProspectContactPoint,
    ProspectEvent,
    ProspectKind,
    ProspectNote,
    ProspectScore,
    ProspectStatus,
    ProspectTask,
    Quadrant,
)
from app.domains.staff.audit import Actor, record
from app.domains.staff.models import StaffUser

TIMELINE_LIMIT = 200


class ContactPointOut(BaseModel):
    id: uuid.UUID
    channel: ProspectChannel
    masked: str
    verified: bool
    source: str


class ConsentOut(BaseModel):
    channel: ProspectChannel
    basis: ConsentBasis | None
    status: ConsentStatus | None  # None: nothing recorded (WhatsApp without opt-in)
    source: ConsentSource | None
    granted_at: datetime | None
    revoked_at: datetime | None


class ScoreOut(BaseModel):
    p: float
    e: float
    coverage: float
    priority: float
    insufficient: bool
    p_components: dict[str, Any]
    e0: float
    e0_inputs: dict[str, Any]
    e1: float
    e1_events: list[dict[str, Any]]
    blend_alpha: float
    touches: int
    quadrant: Quadrant | None
    model_version: str
    scored_at: datetime
    drivers: list[dict[str, Any]]


class EnrichmentOut(BaseModel):
    id: uuid.UUID
    source: str
    source_label: str | None
    field: str
    value: Any
    confidence: float
    collected_at: datetime
    review_status: EnrichmentReview
    needs_review: bool
    used: bool


class ProspectTimelineItem(BaseModel):
    id: uuid.UUID
    type: str
    channel: str | None
    payload: dict[str, Any]
    actor_type: ActorType
    actor_name: str | None
    created_at: datetime


class ProspectTaskOut(BaseModel):
    id: uuid.UUID
    title: str
    due_at: datetime | None
    owner_name: str | None
    via_claude: bool
    completed_at: datetime | None


class NoteOut(BaseModel):
    id: uuid.UUID
    body: str
    author_name: str | None
    via_claude: bool
    created_at: datetime


class RegionRow(BaseModel):
    neighborhood: str
    our_stock: int
    searches_per_month: int | None  # not measured yet ("Liga depois")


class PersonRef(BaseModel):
    id: uuid.UUID
    name: str


class ProspectOut(BaseModel):
    id: uuid.UUID
    name: str
    creci: str | None  # None: CRECI pendente
    kind: ProspectKind
    status: ProspectStatus
    quadrant: Quadrant | None
    quadrant_override: Quadrant | None
    quadrant_override_reason: str | None
    holdout: bool
    agency: PersonRef | None
    agency_name: str | None
    team_size: int | None
    city: str | None
    neighborhoods: list[str]
    registered_year: int | None
    owner: PersonRef | None
    contact_points: list[ContactPointOut]
    consents: list[ConsentOut]
    suppressed_at: datetime | None
    suppression_reason: str | None
    converted_account_id: uuid.UUID | None
    converted_at: datetime | None
    score: ScoreOut | None
    enrichment: list[EnrichmentOut]
    timeline: list[ProspectTimelineItem]
    tasks: list[ProspectTaskOut]
    notes: list[NoteOut]
    region: list[RegionRow]
    is_demo: bool


async def _names(session: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    wanted = {i for i in ids if i}
    if not wanted:
        return {}
    return dict(
        (
            await session.execute(
                select(StaffUser.id, StaffUser.name).where(StaffUser.id.in_(wanted))
            )
        ).all()
    )


async def _region(session: AsyncSession, neighborhoods: list[str]) -> list[RegionRow]:
    if not neighborhoods:
        return []
    with cross_tenant(session):
        counts = dict(
            (
                await session.execute(
                    select(Property.neighborhood, func.count())
                    .join(Listing, Listing.property_id == Property.id)
                    .where(
                        Property.neighborhood.in_(neighborhoods),
                        Property.is_demo.is_(False),
                        Listing.channel == Channel.MARKETPLACE,
                        Listing.status == ListingStatus.PUBLISHED,
                    )
                    .group_by(Property.neighborhood)
                )
            ).all()
        )
    return [
        RegionRow(neighborhood=n, our_stock=int(counts.get(n, 0)), searches_per_month=None)
        for n in neighborhoods
    ]


async def load(session: AsyncSession, actor: Actor, prospect_id: uuid.UUID) -> ProspectOut:
    prospect = await session.get(Prospect, prospect_id)
    if prospect is None:
        raise AppError("not_found", status_code=404)
    points = list(
        (
            await session.execute(
                select(ProspectContactPoint)
                .where(ProspectContactPoint.prospect_id == prospect.id)
                .order_by(ProspectContactPoint.is_primary.desc(), ProspectContactPoint.created_at)
            )
        ).scalars()
    )
    consents = {
        c.channel: c
        for c in (
            await session.execute(
                select(ProspectConsent).where(ProspectConsent.prospect_id == prospect.id)
            )
        ).scalars()
    }
    run = await scorer.current_run(session)
    score = (
        (
            await session.execute(
                select(ProspectScore).where(
                    ProspectScore.run_id == run.id, ProspectScore.prospect_id == prospect.id
                )
            )
        ).scalar_one_or_none()
        if run
        else None
    )
    records = await records_for(session, prospect.id)
    events = list(
        (
            await session.execute(
                select(ProspectEvent)
                .where(ProspectEvent.prospect_id == prospect.id)
                .order_by(ProspectEvent.created_at.desc())
                .limit(TIMELINE_LIMIT)
            )
        ).scalars()
    )
    tasks = list(
        (
            await session.execute(
                select(ProspectTask)
                .where(ProspectTask.prospect_id == prospect.id)
                .order_by(
                    ProspectTask.completed_at.is_not(None), ProspectTask.due_at.asc().nulls_last()
                )
            )
        ).scalars()
    )
    notes = list(
        (
            await session.execute(
                select(ProspectNote)
                .where(ProspectNote.prospect_id == prospect.id)
                .order_by(ProspectNote.created_at.desc())
            )
        ).scalars()
    )
    names = await _names(
        session,
        {prospect.owner_staff_id}
        | {e.actor_staff_id for e in events}
        | {t.owner_staff_id for t in tasks}
        | {n.author_staff_id for n in notes},
    )
    agency = (
        await session.get(Prospect, prospect.agency_prospect_id)
        if prospect.agency_prospect_id
        else None
    )

    record(session, actor, "prospect.viewed", "prospects", prospect.id)
    await session.flush()
    return ProspectOut(
        id=prospect.id,
        name=prospect.name,
        creci=display_creci(prospect.creci_uf, prospect.creci_number),
        kind=prospect.kind,
        status=prospect.status,
        quadrant=prospect.quadrant,
        quadrant_override=prospect.quadrant_override,
        quadrant_override_reason=prospect.quadrant_override_reason,
        holdout=prospect.holdout,
        agency=PersonRef(id=agency.id, name=agency.name) if agency else None,
        agency_name=prospect.agency_name,
        team_size=prospect.team_size,
        city=prospect.city,
        neighborhoods=list(prospect.neighborhoods),
        registered_year=prospect.registered_year,
        owner=PersonRef(id=prospect.owner_staff_id, name=names.get(prospect.owner_staff_id, ""))
        if prospect.owner_staff_id
        else None,
        contact_points=[
            ContactPointOut(
                id=p.id, channel=p.channel, masked=p.masked, verified=p.verified, source=p.source
            )
            for p in points
        ],
        consents=[
            ConsentOut(
                channel=channel,
                basis=c.basis if c else None,
                status=c.status if c else None,
                source=c.source if c else None,
                granted_at=c.granted_at if c else None,
                revoked_at=c.revoked_at if c else None,
            )
            for channel in (ProspectChannel.WHATSAPP, ProspectChannel.EMAIL)
            for c in [consents.get(channel)]
        ],
        suppressed_at=prospect.suppressed_at,
        suppression_reason=prospect.suppression_reason,
        converted_account_id=prospect.converted_account_id,
        converted_at=prospect.converted_at,
        score=ScoreOut(
            p=score.p,
            e=score.e,
            coverage=score.coverage,
            priority=score.priority,
            insufficient=score.insufficient,
            p_components=score.p_components,
            e0=score.e0,
            e0_inputs=score.e0_inputs,
            e1=score.e1,
            e1_events=score.e1_events,
            blend_alpha=score.blend_alpha,
            touches=score.touches,
            quadrant=score.quadrant,
            model_version=run.model_version if run else "",
            scored_at=score.scored_at,
            drivers=score.drivers,
        )
        if score
        else None,
        enrichment=[
            EnrichmentOut(
                id=r.id,
                source=r.source,
                source_label=r.source_label,
                field=r.field,
                value=r.value,
                confidence=r.confidence,
                collected_at=r.collected_at,
                review_status=r.review_status,
                needs_review=needs_review(r),
                used=usable(r),
            )
            for r in records
        ],
        timeline=[
            ProspectTimelineItem(
                id=e.id,
                type=e.type,
                channel=e.channel.value if e.channel else None,
                payload=e.payload,
                actor_type=e.actor_type,
                actor_name=names.get(e.actor_staff_id) if e.actor_staff_id else None,
                created_at=e.created_at,
            )
            for e in events
        ],
        tasks=[
            ProspectTaskOut(
                id=t.id,
                title=t.title,
                due_at=t.due_at,
                owner_name=names.get(t.owner_staff_id) if t.owner_staff_id else None,
                via_claude=t.via_claude,
                completed_at=t.completed_at,
            )
            for t in tasks
        ],
        notes=[
            NoteOut(
                id=n.id,
                body=n.body,
                author_name=names.get(n.author_staff_id) if n.author_staff_id else None,
                via_claude=n.via_claude,
                created_at=n.created_at,
            )
            for n in notes
        ],
        region=await _region(session, list(prospect.neighborhoods)),
        is_demo=prospect.is_demo,
    )
