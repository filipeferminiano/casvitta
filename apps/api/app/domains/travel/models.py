"""Casvitta Viagens: destinations, their regions and events, and the peak dates.

Platform-level reference tables (no workspace), like the market data: every host's stays point at
them. `uf` + city slug are the dimensions used everywhere (routes, aggregates, analytics).
Destination content (how to get there, regions, events) is curated; demo content carries is_demo.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import Date, ForeignKey, Index, Numeric, SmallInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.models import DemoFlag, Timestamps, UUIDPrimaryKey, str_enum
from app.domains.market_data.models import JSONType


class DestinationKind(StrEnum):
    BEACH = "praia"
    MOUNTAIN = "serra"
    COUNTRYSIDE = "campo"
    CITY = "cidade"


class MacroRegion(StrEnum):
    """The "Destinos por região" groups on /viajar (VG2)."""

    SOUTHEAST = "sudeste"
    SOUTH = "sul"
    NORTHEAST = "nordeste"
    MIDWEST_NORTH = "centro_oeste_norte"


class PriceEffect(StrEnum):
    HIGH = "alto"
    MEDIUM = "medio"


class Destination(UUIDPrimaryKey, Timestamps, DemoFlag, Base):
    """A travel destination: a city or a well-known beach district (Porto de Galinhas, in Ipojuca).

    is_demo marks demo *content* (access, regions, events): the reference row itself (name, UF,
    kind) is real geography.
    """

    __tablename__ = "destinations"
    __table_args__ = (
        UniqueConstraint("state", "slug", name="uq_destinations_state_slug"),
        Index("ix_destinations_macro_region", "macro_region"),
    )

    state: Mapped[str] = mapped_column(String(2))  # UF, upper case
    slug: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[DestinationKind] = mapped_column(str_enum(DestinationKind, 16))
    macro_region: Mapped[MacroRegion] = mapped_column(str_enum(MacroRegion, 24))
    # IANA zone: trip reminders are sent between 9h and 20h destination time.
    timezone: Mapped[str] = mapped_column(String(40), default="America/Sao_Paulo")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    # How to get there: {"airports": [{"iata", "name", "distance_km"}], "bus": str | None}.
    access: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    # Order inside its macro region on /viajar.
    position: Mapped[int] = mapped_column(SmallInteger, default=0)

    regions: Mapped[list[DestinationRegion]] = relationship(
        back_populates="destination",
        order_by="DestinationRegion.position",
        cascade="all, delete-orphan",
    )
    events: Mapped[list[DestinationEvent]] = relationship(
        back_populates="destination", cascade="all, delete-orphan"
    )


class DestinationRegion(UUIDPrimaryKey, Timestamps, DemoFlag, Base):
    """A beach, neighborhood or area inside a destination ("Onde ficar em …")."""

    __tablename__ = "destination_regions"
    __table_args__ = (
        UniqueConstraint("destination_id", "slug", name="uq_destination_regions_slug"),
    )

    destination_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("destinations.id", ondelete="CASCADE"), index=True
    )
    slug: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(120))
    # One-line profile ("Centro, restaurantes, tudo a pé").
    profile: Mapped[str] = mapped_column(String(200))
    position: Mapped[int] = mapped_column(SmallInteger, default=0)

    destination: Mapped[Destination] = relationship(back_populates="regions")


class DestinationEvent(UUIDPrimaryKey, Timestamps, DemoFlag, Base):
    """Recurring events that move prices (Natal Luz, Festival de Cinema…)."""

    __tablename__ = "destination_events"

    destination_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("destinations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    months: Mapped[list[int]] = mapped_column(JSONType, default=list)  # 1–12
    price_effect: Mapped[PriceEffect] = mapped_column(str_enum(PriceEffect, 8))

    destination: Mapped[Destination] = relationship(back_populates="events")


class PeakDate(UUIDPrimaryKey, Timestamps, Base):
    """A national peak window (Réveillon, Carnaval, long weekends). `key` is the URL slug of the
    peak-date pages (/viajar/[uf]/[cidade]/[key]) and the GA4 `peak_date` param; `year` is the year
    the window ends in (Réveillon 2026/27 is 2027)."""

    __tablename__ = "peak_dates"
    __table_args__ = (UniqueConstraint("key", "year", name="uq_peak_dates_key_year"),)

    key: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(80))
    year: Mapped[int] = mapped_column(SmallInteger)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    # Shown in the "Datas fortes" table on /viajar (the long weekends only get their pages).
    featured: Mapped[bool] = mapped_column(default=False)
