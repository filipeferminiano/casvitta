"""Control group (BO20): deterministic at import, hash(prospect_id, salt) mod 10 == 0.

The salt is generated once, stored in prospecting_settings and never changes: changing it would
reshuffle the experiment. `holdout_salt` creates it on first use with INSERT ... ON CONFLICT DO
NOTHING, so two concurrent imports agree on the same value.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.prospecting.models import ProspectingSetting

SALT_KEY = "holdout_salt"
MODULUS = 10


def is_holdout(prospect_id: uuid.UUID, salt: str) -> bool:
    digest = hashlib.sha256(f"{salt}:{prospect_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % MODULUS == 0


async def holdout_salt(session: AsyncSession) -> str:
    await session.execute(
        insert(ProspectingSetting)
        .values(key=SALT_KEY, value=secrets.token_hex(16))
        .on_conflict_do_nothing(index_elements=["key"])
    )
    value = (
        await session.execute(
            select(ProspectingSetting.value).where(ProspectingSetting.key == SALT_KEY)
        )
    ).scalar_one()
    return str(value)
