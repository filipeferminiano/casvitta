"""Sign-up handoff: a prospect who becomes a customer is linked to their account.

Match order: CRECI (UF + number + letter) first, then CNPJ, then a verified e-mail. Sign-in
e-mails are verified by the magic link, so a user's e-mail counts as verified. Accounts have no
CNPJ field yet (agency sign-up does not collect it), so that step matches nothing today.

Linking sets the prospect to "converted", records the event, and leaves a note on the account
for CRECI verification (BO2) and broker success (BO11-BO15). It never verifies a CRECI: that
stays a person's decision in BO2.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import FieldCipher
from app.core.tenancy import cross_tenant
from app.core.time import utcnow
from app.domains.accounts.models import AccountNote, BrokerProfile, User
from app.domains.prospecting.contacts import contact_hash, normalize_email
from app.domains.prospecting.creci import display_creci
from app.domains.prospecting.events import EventType, add_event
from app.domains.prospecting.models import (
    Prospect,
    ProspectChannel,
    ProspectContactPoint,
    ProspectStatus,
)


def canonical_creci(number: str | None, kind: str | None) -> str | None:
    digits = re.sub(r"\D", "", number or "")
    if not digits:
        return None
    return f"{int(digits)}-{'J' if (kind or 'F').upper() == 'J' else 'F'}"


async def _by_creci(session: AsyncSession, uf: str | None, number: str | None) -> Prospect | None:
    if not uf or not number:
        return None
    return (
        await session.execute(
            select(Prospect).where(Prospect.creci_uf == uf, Prospect.creci_number == number)
        )
    ).scalar_one_or_none()


async def _by_email(
    session: AsyncSession, cipher: FieldCipher, email: str | None
) -> Prospect | None:
    normalized = normalize_email(email or "")
    if not normalized:
        return None
    value_hash = contact_hash(cipher, ProspectChannel.EMAIL, normalized)
    return (
        await session.execute(
            select(Prospect)
            .join(ProspectContactPoint, ProspectContactPoint.prospect_id == Prospect.id)
            .where(ProspectContactPoint.value_hash == value_hash)
            .limit(1)
        )
    ).scalar_one_or_none()


async def link_broker(
    session: AsyncSession, cipher: FieldCipher, profile: BrokerProfile, email: str | None
) -> Prospect | None:
    """Links the broker's prospect record, if any. Safe to call again (no second link)."""
    number = canonical_creci(
        profile.creci_number, profile.creci_kind.value if profile.creci_kind else None
    )
    prospect = await _by_creci(session, profile.creci_state, number)
    matched_on = "creci"
    if prospect is None:
        prospect = await _by_email(session, cipher, email)
        matched_on = "email"
    if prospect is None or prospect.converted_account_id is not None:
        return None
    now = utcnow()
    prospect.converted_account_id = profile.workspace_id
    prospect.converted_at = now
    prospect.status = ProspectStatus.CONVERTED
    add_event(
        session,
        prospect.id,
        EventType.CONVERTED,
        None,
        matched_on=matched_on,
        workspace_id=str(profile.workspace_id),
    )
    session.add(
        AccountNote(
            workspace_id=profile.workspace_id,
            staff_user_id=None,
            body=(
                f"Veio da prospecção: {prospect.name}, "
                f"{display_creci(prospect.creci_uf, prospect.creci_number) or 'CRECI pendente'} "
                f"(correspondência por {'CRECI' if matched_on == 'creci' else 'e-mail'})."
            ),
            created_at=now,
        )
    )
    await session.flush()
    return prospect


async def reconcile(session: AsyncSession, cipher: FieldCipher) -> int:
    """Nightly: links sign-ups that happened without a CRECI change (e-mail matches)."""
    linked = 0
    with cross_tenant(session):
        rows = (
            await session.execute(
                select(BrokerProfile, User.email).join(User, User.id == BrokerProfile.user_id)
            )
        ).all()
        for profile, email in rows:
            if await link_broker(session, cipher, profile, email):
                linked += 1
    return linked
