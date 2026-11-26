"""Consent per prospect x channel x purpose, opt-outs and the permanent do-not-contact list.

- E-mail first touch rests on legitimate interest (B2B prospecting, LGPD art. 7 IX), recorded at
  import with the job's source and legal-basis note. An unsubscribe, a hard bounce or a complaint
  revokes it and suppresses the channel.
- WhatsApp needs a recorded opt-in (Meta policy: the person gave us the number and opted in to
  messages from Casvitta). The proof says who, when, where and the exact text shown. A purchased
  list or a reply inside a service window is never an opt-in.
- A request to stop contact altogether suppresses the prospect permanently: every channel, and a
  suppression row by CRECI and by contact blind index that outlives retention.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.time import utcnow
from app.domains.prospecting.events import EventType, add_event
from app.domains.prospecting.models import (
    ConsentBasis,
    ConsentPurpose,
    ConsentSource,
    ConsentStatus,
    EventChannel,
    Prospect,
    ProspectChannel,
    ProspectConsent,
    ProspectContactPoint,
    ProspectImportJob,
    ProspectStatus,
    ProspectSuppression,
)
from app.domains.staff.audit import Actor, record

OPT_IN_SOURCES = frozenset(
    {
        ConsentSource.EMAIL_LINK,
        ConsentSource.WEB_FORM,
        ConsentSource.PHONE_REQUEST,
        ConsentSource.INBOUND,
    }
)
PROOF_FIELDS = ("who", "when", "where", "text_shown")
CHANNEL_SUPPRESSING = frozenset(
    {
        ConsentSource.UNSUBSCRIBE,
        ConsentSource.WHATSAPP_STOP,
        ConsentSource.BOUNCE,
        ConsentSource.COMPLAINT,
        ConsentSource.STAFF,
    }
)


async def _consent(
    session: AsyncSession, prospect_id: uuid.UUID, channel: ProspectChannel
) -> ProspectConsent | None:
    return (
        await session.execute(
            select(ProspectConsent).where(
                ProspectConsent.prospect_id == prospect_id,
                ProspectConsent.channel == channel,
                ProspectConsent.purpose == ConsentPurpose.OUTREACH,
            )
        )
    ).scalar_one_or_none()


async def record_legitimate_interest(
    session: AsyncSession, prospect_id: uuid.UUID, job: ProspectImportJob, now: datetime
) -> None:
    """E-mail basis at import. Never overrides a revocation (an unsubscribe stays)."""
    await record_legitimate_interest_basis(
        session,
        prospect_id,
        {
            "import_job_id": str(job.id),
            "source": job.source_label,
            "legal_basis_note": job.legal_basis_note,
        },
        now,
    )


async def record_legitimate_interest_basis(
    session: AsyncSession, prospect_id: uuid.UUID, proof: dict[str, str], now: datetime
) -> None:
    """E-mail basis with its proof (source and legal-basis note). Never overrides a revocation."""
    existing = await _consent(session, prospect_id, ProspectChannel.EMAIL)
    if existing is not None:
        return
    session.add(
        ProspectConsent(
            prospect_id=prospect_id,
            channel=ProspectChannel.EMAIL,
            purpose=ConsentPurpose.OUTREACH,
            basis=ConsentBasis.LEGITIMATE_INTEREST,
            status=ConsentStatus.GRANTED,
            source=ConsentSource.IMPORT,
            proof={**proof, "recorded_at": now.isoformat()},
            granted_at=now,
        )
    )


async def grant_opt_in(  # noqa: PLR0917
    session: AsyncSession,
    prospect: Prospect,
    channel: ProspectChannel,
    source: ConsentSource,
    proof: dict[str, Any],
    actor: Actor | None,
) -> ProspectConsent:
    if source not in OPT_IN_SOURCES:
        raise AppError("prospecting.opt_in_source_invalid", status_code=422)
    missing = [f for f in PROOF_FIELDS if not proof.get(f)]
    if missing:
        raise AppError(
            "prospecting.opt_in_proof_missing", status_code=422, fields=", ".join(missing)
        )
    if prospect.suppressed_at is not None:
        raise AppError("prospecting.suppressed", status_code=409)
    now = utcnow()
    consent = await _consent(session, prospect.id, channel)
    if consent is None:
        consent = ProspectConsent(
            prospect_id=prospect.id, channel=channel, purpose=ConsentPurpose.OUTREACH
        )
        session.add(consent)
    consent.basis = ConsentBasis.OPT_IN
    consent.status = ConsentStatus.GRANTED
    consent.source = source
    consent.proof = proof
    consent.granted_at = now
    consent.revoked_at = None
    consent.revoked_source = None
    add_event(
        session,
        prospect.id,
        EventType.CONSENT_GRANTED,
        actor,
        channel=EventChannel(channel.value),
        source=source.value,
    )
    if actor is not None:
        record(
            session,
            actor,
            "prospect.opt_in_recorded",
            "prospects",
            prospect.id,
            channel=channel.value,
            source=source.value,
        )
    return consent


async def revoke_channel(  # noqa: PLR0917
    session: AsyncSession,
    prospect: Prospect,
    channel: ProspectChannel,
    source: ConsentSource,
    actor: Actor | None,
    reason: str,
) -> None:
    """Revokes the channel and adds its contact points to the do-not-contact list."""
    now = utcnow()
    consent = await _consent(session, prospect.id, channel)
    if consent is None:
        consent = ProspectConsent(
            prospect_id=prospect.id,
            channel=channel,
            purpose=ConsentPurpose.OUTREACH,
            basis=ConsentBasis.LEGITIMATE_INTEREST,
            source=source,
            proof={},
        )
        session.add(consent)
    consent.status = ConsentStatus.REVOKED
    consent.revoked_at = now
    consent.revoked_source = source
    for value_hash in await _hashes(session, prospect.id, channel):
        session.add(
            ProspectSuppression(
                prospect_id=prospect.id,
                value_hash=value_hash,
                channel=channel,
                reason=reason,
                source=source,
            )
        )
    add_event(
        session,
        prospect.id,
        EventType.CONSENT_REVOKED,
        actor,
        channel=EventChannel(channel.value),
        source=source.value,
    )
    if actor is not None:
        record(
            session,
            actor,
            "prospect.channel_suppressed",
            "prospects",
            prospect.id,
            reason=reason,
            channel=channel.value,
        )


async def suppress_prospect(
    session: AsyncSession,
    prospect: Prospect,
    source: ConsentSource,
    actor: Actor | None,
    reason: str,
) -> None:
    """Never contact this person again, on any channel, through any import."""
    if prospect.suppressed_at is not None:
        return
    now = utcnow()
    prospect.suppressed_at = now
    prospect.suppression_reason = reason
    prospect.status = ProspectStatus.SUPPRESSED
    await session.execute(
        update(ProspectConsent)
        .where(
            ProspectConsent.prospect_id == prospect.id,
            ProspectConsent.status == ConsentStatus.GRANTED,
        )
        .values(status=ConsentStatus.REVOKED, revoked_at=now, revoked_source=source)
    )
    session.add(
        ProspectSuppression(
            prospect_id=prospect.id,
            creci_uf=prospect.creci_uf,
            creci_number=prospect.creci_number,
            reason=reason,
            source=source,
        )
    )
    for value_hash in await _hashes(session, prospect.id, None):
        session.add(
            ProspectSuppression(
                prospect_id=prospect.id, value_hash=value_hash, reason=reason, source=source
            )
        )
    add_event(session, prospect.id, EventType.SUPPRESSED, actor, source=source.value, reason=reason)
    if actor is not None:
        record(session, actor, "prospect.suppressed", "prospects", prospect.id, reason=reason)


async def _hashes(
    session: AsyncSession, prospect_id: uuid.UUID, channel: ProspectChannel | None
) -> list[str]:
    query = select(ProspectContactPoint.value_hash).where(
        ProspectContactPoint.prospect_id == prospect_id
    )
    if channel is not None:
        query = query.where(ProspectContactPoint.channel == channel)
    return list(dict.fromkeys((await session.execute(query)).scalars()))


async def suppressed_crecis(
    session: AsyncSession, keys: set[tuple[str, str]]
) -> set[tuple[str, str]]:
    """Which (uf, number) pairs are on the permanent do-not-contact list."""
    if not keys:
        return set()
    rows = await session.execute(
        select(ProspectSuppression.creci_uf, ProspectSuppression.creci_number).where(
            ProspectSuppression.creci_number.in_({number for _, number in keys}),
            ProspectSuppression.channel.is_(None),
        )
    )
    return {(uf, number) for uf, number in rows if uf and number and (uf, number) in keys}


async def suppressed_hashes(
    session: AsyncSession, hashes: set[str]
) -> dict[str, ProspectChannel | None]:
    """Blind index -> suppressed channel (None: every channel)."""
    if not hashes:
        return {}
    rows = await session.execute(
        select(ProspectSuppression.value_hash, ProspectSuppression.channel).where(
            ProspectSuppression.value_hash.in_(hashes)
        )
    )
    out: dict[str, ProspectChannel | None] = {}
    for value_hash, channel in rows:
        if value_hash is None:
            continue
        out[value_hash] = (
            None
            if (channel is None or (value_hash in out and out[value_hash] is None))
            else channel
        )
    return out
