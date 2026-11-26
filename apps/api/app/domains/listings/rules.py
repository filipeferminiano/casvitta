"""Publication gate (CLAUDE.md rule 1). Pure: callers load the rows, these decide.

A property reaches a public channel only when every check passes. Owner authorizations are no
longer required (the old rule 2 was removed on 26/11/2026); the `owner_authorizations` table is
kept as dormant data and nothing reads it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.domains.properties.models import Property, PropertyStatus


class Blocker(StrEnum):
    PROPERTY_NOT_ACTIVE = "property_not_active"
    NO_RESPONSIBLE_BROKER = "no_responsible_broker"
    CRECI_UNVERIFIED = "creci_unverified"
    PUBLISHING_PAUSED = "publishing_paused"
    FEWER_PHOTOS = "fewer_photos"  # CRM mockup 04: minimum photos (config)


MIN_PHOTOS = 5


@dataclass(frozen=True, slots=True)
class BrokerFacts:
    creci_verified_at: datetime | None


def publish_blockers(
    prop: Property,
    broker: BrokerFacts | None,
    *,
    workspace_paused: bool = False,
    photos: int | None = None,
    min_photos: int = MIN_PHOTOS,
) -> list[Blocker]:
    """`photos` None = not checked."""
    blockers: list[Blocker] = []
    if prop.status != PropertyStatus.ACTIVE:
        blockers.append(Blocker.PROPERTY_NOT_ACTIVE)
    if broker is None:
        blockers.append(Blocker.NO_RESPONSIBLE_BROKER)
    elif broker.creci_verified_at is None:
        blockers.append(Blocker.CRECI_UNVERIFIED)
    if photos is not None and photos < min_photos:
        blockers.append(Blocker.FEWER_PHOTOS)
    if workspace_paused:
        blockers.append(Blocker.PUBLISHING_PAUSED)
    return blockers
