"""BO17 · Fila: the scored base by quadrant, ordered by priority (P × E / 100).

Serves the newest succeeded score run. When the newest run failed (or none ran in the last day)
the queue keeps serving the last good one and says so ("scores not updated"). Contact points are
masked. The control group (holdout) is listed apart, in a seeded random order that ignores the
score; reach-only mode orders by reachability, then the same seeded order.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, and_, any_, cast, func, literal, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.settings import Settings
from app.core.time import TZ, utcnow
from app.domains.prospecting import scorer
from app.domains.prospecting.creci import display_creci
from app.domains.prospecting.enrichment import REVIEW_THRESHOLD
from app.domains.prospecting.events import CONTACT_TYPES, EventType
from app.domains.prospecting.holdout import holdout_salt
from app.domains.prospecting.models import (
    ConsentBasis,
    ConsentStatus,
    EnrichmentRecord,
    EnrichmentReview,
    Prospect,
    ProspectChannel,
    ProspectConsent,
    ProspectContactPoint,
    ProspectEvent,
    ProspectingSetting,
    ProspectKind,
    ProspectScore,
    ProspectStatus,
    ProspectTask,
    Quadrant,
    ScoreRunStatus,
)
from app.domains.staff.audit import Actor
from app.domains.staff.models import StaffUser

PAGE = 50
REACH_ONLY_KEY = "reach_only"
STALE_AFTER = timedelta(hours=26)
HIDDEN_STATUSES = (ProspectStatus.SUPPRESSED, ProspectStatus.CONVERTED)
LastContact = Literal["never", "7d", "30d", "older"]


class QueueFilters(BaseModel):
    quadrant: Quadrant = Quadrant.CLOSE_NOW
    insufficient: bool = False  # the "dados insuficientes" list (no quadrant yet)
    mine: bool = False
    neighborhood: str | None = Field(default=None, max_length=120)
    kind: ProspectKind | None = None
    listings_min: int | None = Field(default=None, ge=0)
    owner: uuid.UUID | None = None
    unassigned: bool = False
    last_contact: LastContact | None = None
    q: str | None = Field(default=None, max_length=120)
    holdout: bool = False  # "Mostrar grupo de controle"
    creci: Literal["pending", "confirmed"] | None = None  # "CRECI pendente" or with a number
    offset: int = Field(default=0, ge=0)


class OwnerOut(BaseModel):
    id: uuid.UUID
    name: str


class LastContactOut(BaseModel):
    at: datetime
    channel: str | None
    type: str


class NextStepOut(BaseModel):
    kind: Literal["task", "first_contact", "follow_up"]
    title: str | None
    due_at: datetime | None


class Driver(BaseModel):
    kind: Literal["p", "e1"]
    key: str
    points: float | None
    percentile: float | None
    value: Any = None


class ProspectQueueItem(BaseModel):
    id: uuid.UUID
    name: str
    creci: str | None  # None: CRECI pendente
    kind: ProspectKind
    agency_name: str | None
    team_size: int | None
    neighborhoods: list[str]
    active_listings: int | None
    p: float
    e: float
    coverage: float
    priority: float
    quadrant: Quadrant | None
    insufficient: bool
    holdout: bool
    status: ProspectStatus
    phone: str | None  # masked
    channels: list[Literal["email", "whatsapp", "phone"]]
    last_contact: LastContactOut | None
    next_step: NextStepOut
    owner: OwnerOut | None
    drivers: list[Driver]
    is_demo: bool


class SendCounter(BaseModel):
    channel: Literal["whatsapp", "email"]
    used: int
    limit: int


class DayLine(BaseModel):
    close_now: int
    replies_to_handle: int
    sends: list[SendCounter]


class NeedsYou(BaseModel):
    replies: int
    replies_overnight: int
    tasks_due_today: int
    demos_today: int
    matches_to_review: int
    insufficient: int


class ScoresState(BaseModel):
    state: Literal["ok", "stale", "none"]
    model_version: str | None
    last_scored_at: datetime | None
    last_failed_at: datetime | None
    retry_at: datetime | None


class QueueOut(BaseModel):
    has_base: bool
    scores: ScoresState
    reach_only: bool
    day: DayLine
    needs_you: NeedsYou
    quadrants: dict[Quadrant, int]
    holdout_count: int
    total: int
    items: list[ProspectQueueItem]


# ------------------------------------------------------------------ settings


async def reach_only(session: AsyncSession) -> bool:
    value = await session.scalar(
        select(ProspectingSetting.value).where(ProspectingSetting.key == REACH_ONLY_KEY)
    )
    return bool(value)


def day_bounds(now: datetime) -> tuple[datetime, datetime]:
    local = now.astimezone(TZ)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=1)


async def scores_state(session: AsyncSession, settings: Settings, now: datetime) -> ScoresState:
    good = await scorer.current_run(session)
    latest = await scorer.latest_run(session)
    failed_at = (
        latest.finished_at
        if latest is not None and latest.status == ScoreRunStatus.FAILED
        else None
    )
    if good is None:
        return ScoresState(
            state="none",
            model_version=None,
            last_scored_at=None,
            last_failed_at=failed_at,
            retry_at=None,
        )
    assert good.finished_at is not None  # noqa: S101 - succeeded runs always finish
    stale = failed_at is not None or now - good.finished_at > STALE_AFTER
    retry_at = None
    if stale:
        start, _ = day_bounds(now)
        retry = start + timedelta(hours=settings.prospect_score_retry_hour)
        retry_at = retry if retry > now else retry + timedelta(days=1)
    return ScoresState(
        state="stale" if stale else "ok",
        model_version=good.model_version,
        last_scored_at=good.finished_at,
        last_failed_at=failed_at,
        retry_at=retry_at,
    )


# ------------------------------------------------------------------ queue


def _last_contact_subquery() -> Any:
    types = [t.value for t in CONTACT_TYPES] + [EventType.REPLIED.value]
    return (
        select(
            ProspectEvent.prospect_id,
            ProspectEvent.created_at.label("at"),
            ProspectEvent.channel.label("channel"),
            ProspectEvent.type.label("type"),
        )
        .where(ProspectEvent.type.in_(types))
        .ext(distinct_on(ProspectEvent.prospect_id))
        .order_by(ProspectEvent.prospect_id, ProspectEvent.created_at.desc())
        .subquery()
    )


async def build(  # noqa: PLR0912, PLR0915
    session: AsyncSession, actor: Actor, settings: Settings, filters: QueueFilters
) -> QueueOut:
    now = utcnow()
    has_base = bool(await session.scalar(select(func.count()).select_from(Prospect)))
    state = await scores_state(session, settings, now)
    reach = await reach_only(session)
    run = await scorer.current_run(session)
    start, end = day_bounds(now)

    tasks_due = select(func.count()).where(
        ProspectTask.completed_at.is_(None), ProspectTask.due_at < end
    )
    demos_today = select(func.count()).where(
        ProspectTask.completed_at.is_(None),
        ProspectTask.due_at >= start,
        ProspectTask.due_at < end,
        ProspectTask.title.ilike("demo%"),
    )
    if filters.mine and actor.staff_id:
        tasks_due = tasks_due.where(ProspectTask.owner_staff_id == actor.staff_id)
        demos_today = demos_today.where(ProspectTask.owner_staff_id == actor.staff_id)
    review = (
        select(func.count())
        .select_from(EnrichmentRecord)
        .join(Prospect, Prospect.id == EnrichmentRecord.prospect_id)
        .where(
            EnrichmentRecord.review_status == EnrichmentReview.AUTO,
            EnrichmentRecord.confidence < REVIEW_THRESHOLD,
            Prospect.suppressed_at.is_(None),
        )
    )
    empty = QueueOut(
        has_base=has_base,
        scores=state,
        reach_only=reach,
        day=DayLine(close_now=0, replies_to_handle=0, sends=_sends()),
        needs_you=NeedsYou(
            replies=0,
            replies_overnight=0,
            tasks_due_today=int(await session.scalar(tasks_due) or 0),
            demos_today=int(await session.scalar(demos_today) or 0),
            matches_to_review=int(await session.scalar(review) or 0),
            insufficient=0,
        ),
        quadrants={q: 0 for q in Quadrant},
        holdout_count=0,
        total=0,
        items=[],
    )
    if run is None:
        return empty

    visible: list[ColumnElement[bool]] = [
        ProspectScore.run_id == run.id,
        Prospect.status.not_in(HIDDEN_STATUSES),
        Prospect.suppressed_at.is_(None),
    ]
    base = (
        select(ProspectScore, Prospect)
        .join(Prospect, Prospect.id == ProspectScore.prospect_id)
        .where(*visible)
    )
    counts = dict(
        (
            await session.execute(
                select(Prospect.quadrant, func.count())
                .join(ProspectScore, ProspectScore.prospect_id == Prospect.id)
                .where(*visible, Prospect.holdout.is_(False), Prospect.quadrant.is_not(None))
                .group_by(Prospect.quadrant)
            )
        ).all()
    )
    insufficient = int(
        await session.scalar(
            select(func.count())
            .select_from(ProspectScore)
            .join(Prospect, Prospect.id == ProspectScore.prospect_id)
            .where(
                *visible, ProspectScore.insufficient.is_(True), Prospect.quadrant_override.is_(None)
            )
        )
        or 0
    )
    holdout_count = int(
        await session.scalar(
            select(func.count())
            .select_from(ProspectScore)
            .join(Prospect, Prospect.id == ProspectScore.prospect_id)
            .where(*visible, Prospect.holdout.is_(True))
        )
        or 0
    )

    query = base
    if filters.holdout:
        query = query.where(Prospect.holdout.is_(True))
    else:
        query = query.where(Prospect.holdout.is_(False))
        if filters.insufficient:
            query = query.where(ProspectScore.insufficient.is_(True), Prospect.quadrant.is_(None))
        else:
            query = query.where(Prospect.quadrant == filters.quadrant)
    if filters.mine and actor.staff_id:
        query = query.where(Prospect.owner_staff_id == actor.staff_id)
    if filters.owner:
        query = query.where(Prospect.owner_staff_id == filters.owner)
    if filters.unassigned:
        query = query.where(Prospect.owner_staff_id.is_(None))
    if filters.neighborhood:
        query = query.where(literal(filters.neighborhood) == any_(Prospect.neighborhoods))
    if filters.kind:
        query = query.where(Prospect.kind == filters.kind)
    if filters.creci == "pending":
        query = query.where(Prospect.creci_number.is_(None))
    elif filters.creci == "confirmed":
        query = query.where(Prospect.creci_number.is_not(None))
    if filters.listings_min is not None:
        listings = cast(ProspectScore.p_components["inventory"]["value"].astext, Integer)
        query = query.where(listings >= filters.listings_min)
    if filters.q:
        term = f"%{filters.q.strip()}%"
        digits = "".join(c for c in filters.q if c.isdigit())
        conditions = [Prospect.name.ilike(term)]
        if digits:
            conditions.append(Prospect.creci_number.like(f"{int(digits)}%"))
            if len(digits) >= 8:
                conditions.append(Prospect.cnpj.like(f"{digits}%"))
        from sqlalchemy import or_  # noqa: PLC0415

        query = query.where(or_(*conditions))
    last = _last_contact_subquery()
    query = query.outerjoin(last, last.c.prospect_id == Prospect.id)
    if filters.last_contact == "never":
        query = query.where(last.c.at.is_(None))
    elif filters.last_contact == "7d":
        query = query.where(last.c.at >= now - timedelta(days=7))
    elif filters.last_contact == "30d":
        query = query.where(
            and_(last.c.at < now - timedelta(days=7), last.c.at >= now - timedelta(days=30))
        )
    elif filters.last_contact == "older":
        query = query.where(last.c.at < now - timedelta(days=30))

    salt = await holdout_salt(session)
    seeded = func.md5(literal(salt) + cast(Prospect.id, String))
    order: list[Any]
    if filters.holdout:
        order = [seeded]
    elif reach:
        reach_value = cast(ProspectScore.e0_inputs["reachability"].astext, Integer)
        order = [reach_value.desc(), seeded]
    else:
        order = [ProspectScore.priority.desc(), Prospect.id]
    total = int(await session.scalar(select(func.count()).select_from(query.subquery())) or 0)
    rows = (
        await session.execute(
            query.add_columns(last.c.at, last.c.channel, last.c.type)
            .order_by(*order)
            .offset(filters.offset)
            .limit(PAGE)
        )
    ).all()
    items = await _items(session, list(rows))
    return QueueOut(
        has_base=has_base,
        scores=state,
        reach_only=reach,
        day=DayLine(
            close_now=int(counts.get(Quadrant.CLOSE_NOW, 0)),
            replies_to_handle=0,
            sends=_sends(),
        ),
        needs_you=empty.needs_you.model_copy(update={"insufficient": insufficient}),
        quadrants={q: int(counts.get(q, 0)) for q in Quadrant},
        holdout_count=holdout_count,
        total=total,
        items=items,
    )


def _sends() -> list[SendCounter]:
    """Daily sending counters (PRO-3 fills "used" from outreach messages)."""
    return [
        SendCounter(channel="whatsapp", used=0, limit=50),
        SendCounter(channel="email", used=0, limit=80),
    ]


async def _items(session: AsyncSession, rows: list[Any]) -> list[ProspectQueueItem]:  # noqa: PLR0912
    if not rows:
        return []
    ids = [prospect.id for _, prospect, *_ in rows]
    phones: dict[uuid.UUID, str] = {}
    has_email: set[uuid.UUID] = set()
    for pid, channel, masked in (
        await session.execute(
            select(
                ProspectContactPoint.prospect_id,
                ProspectContactPoint.channel,
                ProspectContactPoint.masked,
            )
            .where(ProspectContactPoint.prospect_id.in_(ids))
            .order_by(ProspectContactPoint.is_primary.desc(), ProspectContactPoint.created_at)
        )
    ).all():
        if channel == ProspectChannel.EMAIL:
            has_email.add(pid)
        else:
            phones.setdefault(pid, masked)
    email_ok: set[uuid.UUID] = set()
    whatsapp_ok: set[uuid.UUID] = set()
    for consent in (
        await session.execute(
            select(ProspectConsent).where(
                ProspectConsent.prospect_id.in_(ids),
                ProspectConsent.status == ConsentStatus.GRANTED,
            )
        )
    ).scalars():
        if consent.channel == ProspectChannel.EMAIL:
            email_ok.add(consent.prospect_id)
        elif consent.channel == ProspectChannel.WHATSAPP and consent.basis == ConsentBasis.OPT_IN:
            whatsapp_ok.add(consent.prospect_id)
    tasks: dict[uuid.UUID, ProspectTask] = {}
    for task in (
        await session.execute(
            select(ProspectTask)
            .where(ProspectTask.prospect_id.in_(ids), ProspectTask.completed_at.is_(None))
            .order_by(ProspectTask.due_at.asc().nulls_last(), ProspectTask.created_at)
        )
    ).scalars():
        tasks.setdefault(task.prospect_id, task)
    owner_ids = {p.owner_staff_id for _, p, *_ in rows if p.owner_staff_id}
    agency_ids = {p.agency_prospect_id for _, p, *_ in rows if p.agency_prospect_id}
    owners = (
        {
            s.id: s
            for s in (
                await session.execute(select(StaffUser).where(StaffUser.id.in_(owner_ids)))
            ).scalars()
        }
        if owner_ids
        else {}
    )
    agencies = (
        dict(
            (
                await session.execute(
                    select(Prospect.id, Prospect.name).where(Prospect.id.in_(agency_ids))
                )
            ).all()
        )
        if agency_ids
        else {}
    )

    items: list[ProspectQueueItem] = []
    for score, prospect, last_at, last_channel, last_type in rows:
        channels: list[Literal["email", "whatsapp", "phone"]] = []
        if prospect.id in has_email and prospect.id in email_ok:
            channels.append("email")
        if prospect.id in whatsapp_ok:
            channels.append("whatsapp")
        if prospect.id in phones:
            channels.append("phone")
        open_task = tasks.get(prospect.id)
        if open_task is not None:
            step = NextStepOut(kind="task", title=open_task.title, due_at=open_task.due_at)
        elif last_at is None:
            step = NextStepOut(kind="first_contact", title=None, due_at=None)
        else:
            step = NextStepOut(kind="follow_up", title=None, due_at=None)
        owner = owners.get(prospect.owner_staff_id) if prospect.owner_staff_id else None
        inventory = (score.p_components.get("inventory") or {}).get("value")
        items.append(
            ProspectQueueItem(
                id=prospect.id,
                name=prospect.name,
                creci=display_creci(prospect.creci_uf, prospect.creci_number),
                kind=prospect.kind,
                agency_name=agencies.get(prospect.agency_prospect_id) or prospect.agency_name
                if prospect.kind == ProspectKind.PF
                else None,
                team_size=prospect.team_size,
                neighborhoods=list(prospect.neighborhoods),
                active_listings=int(inventory) if inventory is not None else None,
                p=score.p,
                e=score.e,
                coverage=score.coverage,
                priority=score.priority,
                quadrant=prospect.quadrant,
                insufficient=score.insufficient and prospect.quadrant is None,
                holdout=prospect.holdout,
                status=prospect.status,
                phone=phones.get(prospect.id),
                channels=channels,
                last_contact=LastContactOut(at=last_at, channel=last_channel, type=last_type)
                if last_at
                else None,
                next_step=step,
                owner=OwnerOut(id=owner.id, name=owner.name) if owner else None,
                drivers=[
                    Driver(
                        **d,
                        value=(score.p_components.get(d["key"]) or {}).get("value")
                        if d["kind"] == "p"
                        else None,
                    )
                    for d in score.drivers
                ],
                is_demo=prospect.is_demo,
            )
        )
    return items
