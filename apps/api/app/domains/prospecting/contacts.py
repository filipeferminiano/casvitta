"""Prospect contact points: normalise, encrypt, mask, and the audited reveal (LGPD).

Lists and API list responses carry `masked` only. The full value leaves the database through
`reveal` alone, which needs the prospecting.reveal permission (sensitive: recent proof of
identity) and a reason, writes audit_log and returns the value for that one request.

Phone and WhatsApp share one blind-index kind ("phone"), so the same number matches across both.
"""

from __future__ import annotations

import re
import uuid

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import FieldCipher
from app.core.errors import AppError
from app.core.masking import mask_email, mask_phone
from app.domains.interest.schemas import normalize_br_phone
from app.domains.prospecting.events import EventType, add_event
from app.domains.prospecting.models import Prospect, ProspectChannel, ProspectContactPoint
from app.domains.staff.audit import Actor, record

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")
# Free mailbox domains say nothing about an agency (PF -> PJ suggestions skip them).
FREE_MAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "hotmail.com",
        "outlook.com",
        "live.com",
        "yahoo.com",
        "yahoo.com.br",
        "bol.com.br",
        "uol.com.br",
        "terra.com.br",
        "icloud.com",
        "ig.com.br",
        "outlook.com.br",
        "hotmail.com.br",
        "live.com.br",
        "msn.com",
        "globo.com",
        "globomail.com",
        "r7.com",
        "me.com",
        "aol.com",
        "zipmail.com.br",
        "protonmail.com",
        "proton.me",
        "gmail.com.br",
        "yahoo.com.ar",
    }
)


def normalize_email(value: str) -> str | None:
    email = (value or "").strip().lower()
    return email if _EMAIL.match(email) else None


def normalize_phone(value: str) -> str | None:
    try:
        return normalize_br_phone(value or "")
    except ValueError:
        return None


def is_mobile(e164: str) -> bool:
    """Brazilian mobile numbers have 9 digits after the area code, starting with 9."""
    return len(e164) == 14 and e164[5] == "9"


def index_kind(channel: ProspectChannel) -> str:
    return "email" if channel == ProspectChannel.EMAIL else "phone"


def contact_hash(cipher: FieldCipher, channel: ProspectChannel, normalized: str) -> str:
    return cipher.blind_index(index_kind(channel), normalized)


def mask(channel: ProspectChannel, normalized: str) -> str:
    masked = mask_email(normalized) if channel == ProspectChannel.EMAIL else mask_phone(normalized)
    return masked or "····"


def email_domain(email: str) -> str | None:
    domain = email.rpartition("@")[2]
    return None if not domain or domain in FREE_MAIL_DOMAINS else domain


async def add_contact_point(
    session: AsyncSession,
    cipher: FieldCipher,
    prospect_id: uuid.UUID,
    channel: ProspectChannel,
    normalized: str,
    *,
    source: str,
    confidence: float = 1.0,
    primary: bool = False,
) -> ProspectContactPoint | None:
    """Adds the point unless the prospect already has it on that channel (None then)."""
    value_hash = contact_hash(cipher, channel, normalized)
    existing = (
        await session.execute(
            select(ProspectContactPoint.id).where(
                ProspectContactPoint.prospect_id == prospect_id,
                ProspectContactPoint.channel == channel,
                ProspectContactPoint.value_hash == value_hash,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return None
    point = ProspectContactPoint(
        prospect_id=prospect_id,
        channel=channel,
        value_ciphertext=cipher.encrypt(normalized),
        key_id=cipher.key_id,
        value_hash=value_hash,
        masked=mask(channel, normalized),
        source=source,
        confidence=confidence,
        is_primary=primary,
    )
    session.add(point)
    return point


class ProspectRevealIn(BaseModel):
    reason: str = Field(min_length=5, max_length=300)

    @field_validator("reason")
    @classmethod
    def _clean(cls, value: str) -> str:
        return " ".join(value.split())


class ProspectRevealOut(BaseModel):
    contact_point_id: uuid.UUID
    channel: ProspectChannel
    value: str


async def reveal(  # noqa: PLR0917
    session: AsyncSession,
    actor: Actor,
    cipher: FieldCipher,
    prospect_id: uuid.UUID,
    contact_point_id: uuid.UUID,
    reason: str,
) -> ProspectRevealOut:
    point = await session.get(ProspectContactPoint, contact_point_id)
    if point is None or point.prospect_id != prospect_id:
        raise AppError("not_found", status_code=404)
    prospect = await session.get(Prospect, prospect_id)
    if prospect is None:
        raise AppError("not_found", status_code=404)
    value = cipher.decrypt(point.value_ciphertext, point.key_id)
    record(
        session,
        actor,
        "prospect.contact_revealed",
        "prospects",
        prospect_id,
        reason=reason,
        channel=point.channel.value,
        contact_point_id=str(point.id),
    )
    add_event(session, prospect_id, EventType.REVEALED, actor, channel_revealed=point.channel.value)
    await session.flush()
    return ProspectRevealOut(contact_point_id=point.id, channel=point.channel, value=value)
