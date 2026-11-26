"""Staff work on prospects: notes, tasks, logged events, assignment, quadrant override, park,
suppress, and the reach-only switch. Every write is audited; events carry the actor type, and
"via Claude" when they come through the MCP server (PRO-4).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import utcnow
from app.domains.prospecting import consent
from app.domains.prospecting.events import EventType, add_event
from app.domains.prospecting.models import (
    ConsentSource,
    EventChannel,
    Prospect,
    ProspectChannel,
    ProspectingSetting,
    ProspectNote,
    ProspectStatus,
    ProspectTask,
    Quadrant,
)
from app.domains.prospecting.queue import REACH_ONLY_KEY
from app.domains.staff.audit import Actor, record
from app.domains.staff.models import StaffUser

# Events staff may log by hand. Outbound messages, opens and clicks come from the senders only.
LoggableEvent = Literal[
    "call_logged",
    "linkedin_logged",
    "replied",
    "positive_reply",
    "demo_booked",
    "demo_attended",
    "first_listing",
    "ten_listings",
]
STATUS_AFTER: dict[str, ProspectStatus] = {
    "call_logged": ProspectStatus.IN_CONTACT,
    "linkedin_logged": ProspectStatus.IN_CONTACT,
    "replied": ProspectStatus.IN_CONTACT,
    "positive_reply": ProspectStatus.IN_CONTACT,
    "demo_booked": ProspectStatus.DEMO_BOOKED,
    "demo_attended": ProspectStatus.DEMO_BOOKED,
    "first_listing": ProspectStatus.ACTIVATED,
    "ten_listings": ProspectStatus.ACTIVATED,
}
CLOSED = frozenset({ProspectStatus.SUPPRESSED, ProspectStatus.CONVERTED})


def _clean(value: str) -> str:
    return " ".join(value.split())


class ProspectNoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class ProspectTaskIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    due_at: datetime | None = None
    owner_staff_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _clean(value)


class EventIn(BaseModel):
    type: LoggableEvent
    channel: EventChannel | None = None
    note: str | None = Field(default=None, max_length=500)
    at: datetime | None = None  # when it happened (defaults to now; never in the future)


class ProspectAssignIn(BaseModel):
    prospect_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    owner_staff_id: uuid.UUID | None


class ReasonIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str) -> str:
        return _clean(value)


class ParkIn(ReasonIn):
    prospect_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class QuadrantIn(ReasonIn):
    quadrant: Quadrant | None  # None removes the override


class SuppressIn(ReasonIn):
    scope: Literal["channel", "all"]
    channel: ProspectChannel | None = None


class ReachOnlyIn(ReasonIn):
    enabled: bool


async def _prospect(
    session: AsyncSession, prospect_id: uuid.UUID, *, lock: bool = False
) -> Prospect:
    prospect = await session.get(Prospect, prospect_id, with_for_update=lock)
    if prospect is None:
        raise AppError("not_found", status_code=404)
    return prospect


async def add_note(
    session: AsyncSession,
    actor: Actor,
    prospect_id: uuid.UUID,
    body: str,
    *,
    via_claude: bool = False,
) -> ProspectNote:
    prospect = await _prospect(session, prospect_id)
    note = ProspectNote(
        prospect_id=prospect.id,
        body=body.strip(),
        author_staff_id=actor.staff_id,
        via_claude=via_claude,
        created_at=utcnow(),
    )
    session.add(note)
    add_event(session, prospect.id, EventType.NOTE_ADDED, actor, via_claude=via_claude)
    record(session, actor, "prospect.note_added", "prospects", prospect.id, via_claude=via_claude)
    await session.flush()
    return note


async def create_task(
    session: AsyncSession,
    actor: Actor,
    prospect_id: uuid.UUID,
    task: ProspectTaskIn,
    *,
    via_claude: bool = False,
) -> ProspectTask:
    prospect = await _prospect(session, prospect_id)
    if task.owner_staff_id and not await session.get(StaffUser, task.owner_staff_id):
        raise AppError("prospecting.owner_unknown", status_code=422)
    row = ProspectTask(
        prospect_id=prospect.id,
        title=task.title,
        due_at=task.due_at,
        owner_staff_id=task.owner_staff_id or actor.staff_id,
        created_by_staff_id=actor.staff_id,
        via_claude=via_claude,
    )
    session.add(row)
    add_event(
        session, prospect.id, EventType.TASK_CREATED, actor, via_claude=via_claude, title=task.title
    )
    record(session, actor, "prospect.task_created", "prospects", prospect.id, via_claude=via_claude)
    await session.flush()
    return row


async def complete_task(
    session: AsyncSession, actor: Actor, task_id: uuid.UUID, *, via_claude: bool = False
) -> ProspectTask:
    task = await session.get(ProspectTask, task_id)
    if task is None:
        raise AppError("not_found", status_code=404)
    if task.completed_at is None:
        task.completed_at = utcnow()
        task.completed_by_staff_id = actor.staff_id
        add_event(
            session,
            task.prospect_id,
            EventType.TASK_COMPLETED,
            actor,
            via_claude=via_claude,
            title=task.title,
        )
        record(
            session,
            actor,
            "prospect.task_completed",
            "prospects",
            task.prospect_id,
            via_claude=via_claude,
        )
        await session.flush()
    return task


async def log_event(
    session: AsyncSession,
    actor: Actor,
    prospect_id: uuid.UUID,
    payload: EventIn,
    *,
    via_claude: bool = False,
) -> None:
    prospect = await _prospect(session, prospect_id, lock=True)
    if prospect.status in CLOSED and payload.type in {"call_logged", "linkedin_logged"}:
        raise AppError("prospecting.closed", status_code=409)
    now = utcnow()
    at = payload.at or now
    if at > now:
        raise AppError("prospecting.event_in_future", status_code=422)
    event = add_event(
        session,
        prospect.id,
        EventType(payload.type),
        actor,
        channel=payload.channel,
        via_claude=via_claude,
        note=payload.note,
    )
    event.created_at = at
    if payload.type == "call_logged":
        prospect.last_contacted_at = max(prospect.last_contacted_at or at, at)
    target = STATUS_AFTER[payload.type]
    order = list(ProspectStatus)
    if prospect.status not in CLOSED and (
        prospect.status in {ProspectStatus.NEW, ProspectStatus.PARKED}
        or order.index(target) > order.index(prospect.status)
    ):
        prospect.status = target
    record(
        session,
        actor,
        "prospect.event_logged",
        "prospects",
        prospect.id,
        type=payload.type,
        via_claude=via_claude,
    )
    await session.flush()


async def assign(session: AsyncSession, actor: Actor, payload: ProspectAssignIn) -> int:
    if payload.owner_staff_id:
        owner = await session.get(StaffUser, payload.owner_staff_id)
        if owner is None or not owner.active:
            raise AppError("prospecting.owner_unknown", status_code=422)
    prospects = list(
        (
            await session.execute(select(Prospect).where(Prospect.id.in_(payload.prospect_ids)))
        ).scalars()
    )
    for prospect in prospects:
        prospect.owner_staff_id = payload.owner_staff_id
        add_event(
            session,
            prospect.id,
            EventType.ASSIGNED,
            actor,
            owner_staff_id=str(payload.owner_staff_id) if payload.owner_staff_id else None,
        )
    record(
        session,
        actor,
        "prospect.assigned",
        "prospects",
        None,
        count=len(prospects),
        owner=str(payload.owner_staff_id),
    )
    await session.flush()
    return len(prospects)


async def set_quadrant(
    session: AsyncSession, actor: Actor, prospect_id: uuid.UUID, payload: QuadrantIn
) -> Prospect:
    prospect = await _prospect(session, prospect_id, lock=True)
    previous = prospect.quadrant
    prospect.quadrant_override = payload.quadrant
    prospect.quadrant_override_reason = payload.reason if payload.quadrant else None
    if payload.quadrant is not None:
        prospect.quadrant = payload.quadrant
    add_event(
        session,
        prospect.id,
        EventType.QUADRANT_CHANGED,
        actor,
        previous=previous.value if previous else None,
        quadrant=payload.quadrant.value if payload.quadrant else None,
        reason=payload.reason,
    )
    record(
        session,
        actor,
        "prospect.quadrant_changed",
        "prospects",
        prospect.id,
        reason=payload.reason,
        quadrant=payload.quadrant.value if payload.quadrant else None,
    )
    await session.flush()
    return prospect


async def park(session: AsyncSession, actor: Actor, payload: ParkIn) -> int:
    prospects = list(
        (
            await session.execute(select(Prospect).where(Prospect.id.in_(payload.prospect_ids)))
        ).scalars()
    )
    for prospect in prospects:
        if prospect.status in CLOSED:
            continue
        prospect.quadrant_override = Quadrant.PARK
        prospect.quadrant_override_reason = payload.reason
        prospect.quadrant = Quadrant.PARK
        add_event(session, prospect.id, EventType.PARKED, actor, reason=payload.reason)
    record(
        session,
        actor,
        "prospect.parked",
        "prospects",
        None,
        reason=payload.reason,
        count=len(prospects),
    )
    await session.flush()
    return len(prospects)


async def suppress(
    session: AsyncSession, actor: Actor, prospect_id: uuid.UUID, payload: SuppressIn
) -> Prospect:
    prospect = await _prospect(session, prospect_id, lock=True)
    if payload.scope == "all":
        await consent.suppress_prospect(
            session, prospect, ConsentSource.STAFF, actor, payload.reason
        )
    else:
        if payload.channel is None:
            raise AppError("prospecting.channel_required", status_code=422)
        await consent.revoke_channel(
            session, prospect, payload.channel, ConsentSource.STAFF, actor, payload.reason
        )
    await session.flush()
    return prospect


async def set_reach_only(session: AsyncSession, actor: Actor, payload: ReachOnlyIn) -> bool:
    await session.execute(
        insert(ProspectingSetting)
        .values(key=REACH_ONLY_KEY, value=payload.enabled, updated_by_staff_id=actor.staff_id)
        .on_conflict_do_update(
            index_elements=["key"],
            set_={
                "value": payload.enabled,
                "updated_at": utcnow(),
                "updated_by_staff_id": actor.staff_id,
            },
        )
    )
    record(
        session,
        actor,
        "prospecting.reach_only_" + ("on" if payload.enabled else "off"),
        "prospecting_settings",
        REACH_ONLY_KEY,
        reason=payload.reason,
    )
    await session.flush()
    return payload.enabled
