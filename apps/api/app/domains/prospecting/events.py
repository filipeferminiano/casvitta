"""The append-only prospect timeline. Rows are only ever added, never updated or deleted.

Event types are a closed list; scoring (E1) reads only the ones listed in scoring.E1_POINTS.
"""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utcnow
from app.domains.prospecting.models import ActorType, EventChannel, ProspectEvent
from app.domains.staff.audit import Actor


class EventType(StrEnum):
    IMPORTED = "imported"
    MERGED = "merged"  # a later import added data to this record
    LINKED_TO_AGENCY = "linked_to_agency"
    ENRICHED = "enriched"
    SCORED = "scored"
    NOTE_ADDED = "note_added"
    TASK_CREATED = "task_created"
    TASK_COMPLETED = "task_completed"
    DRAFT_CREATED = "draft_created"
    MESSAGE_SENT = "message_sent"
    MESSAGE_BLOCKED = "message_blocked"
    OPENED = "opened"
    CLICKED = "clicked"
    REPLIED = "replied"
    POSITIVE_REPLY = "positive_reply"  # or a pricing question
    CALL_LOGGED = "call_logged"
    LINKEDIN_LOGGED = "linkedin_logged"
    DEMO_BOOKED = "demo_booked"
    DEMO_ATTENDED = "demo_attended"
    FIRST_LISTING = "first_listing"
    TEN_LISTINGS = "ten_listings"
    CONSENT_GRANTED = "consent_granted"
    CONSENT_REVOKED = "consent_revoked"
    OPTED_OUT = "opted_out"
    SUPPRESSED = "suppressed"
    ASSIGNED = "assigned"
    QUADRANT_CHANGED = "quadrant_changed"
    PARKED = "parked"
    CONVERTED = "converted"
    REVEALED = "contact_revealed"
    CRECI_CONFIRMED = "creci_confirmed"  # staff checked a website candidate on CRECI-SP


# Outbound touches that count as "contacted" (and lock the pre-registered hypotheses; the
# migration 0027 trigger lists the same two types).
CONTACT_TYPES = frozenset({EventType.MESSAGE_SENT, EventType.CALL_LOGGED})


def actor_type(actor: Actor, *, via_claude: bool = False) -> ActorType:
    if via_claude:
        return ActorType.CLAUDE_MCP
    return ActorType.STAFF if actor.kind == "staff" else ActorType.AUTOMATION


def add_event(
    session: AsyncSession,
    prospect_id: uuid.UUID,
    type_: EventType,
    actor: Actor | None,
    *,
    channel: EventChannel | None = None,
    via_claude: bool = False,
    kind: ActorType | None = None,
    **payload: Any,
) -> ProspectEvent:
    event = ProspectEvent(
        prospect_id=prospect_id,
        type=type_.value,
        channel=channel,
        payload=payload,
        actor_type=kind
        or (actor_type(actor, via_claude=via_claude) if actor else ActorType.AUTOMATION),
        actor_staff_id=actor.staff_id if actor else None,
        created_at=utcnow(),
    )
    session.add(event)
    return event
