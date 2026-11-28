"""Properties banks sell themselves (Caixa first), from their official sale lists.

Platform-level data, not per workspace: nobody at Casvitta intermediates these sales, so no
CRECI applies (rule 1 covers broker-intermediated listings). Casvitta never conducts the sale or
receives payments (rule 13): pages link to the bank's own page and edital.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.models import DemoFlag, Timestamps, UUIDPrimaryKey, str_enum
from app.domains.market_data.models import JSONType
from app.integrations.caixa.parse import BankPropertyType, SaleModality


class BankSource(StrEnum):
    CAIXA = "caixa"


class BankListingStatus(StrEnum):
    ACTIVE = "active"
    DELISTED = "delisted"  # gone from the bank's list; history kept


class MatchLevel(StrEnum):
    BUILDING = "building"  # street + number among ITBI buildings
    NEIGHBORHOOD_STREET = "neighborhood_street"  # Bairro resolved, street in that neighborhood
    STREET_UNIQUE = "street_unique"  # Bairro not resolved, street in exactly one neighborhood
    NEIGHBORHOOD = "neighborhood"  # Bairro resolved only
    UNMATCHED = "unmatched"
    NOT_COVERED = "not_covered"  # city without market data


class EstimateConfidence(StrEnum):
    HIGH = "alta"
    MEDIUM = "media"
    LOW = "baixa"


class BankListingEventKind(StrEnum):
    LISTED = "listed"
    PRICE_CHANGED = "price_changed"
    MODALITY_CHANGED = "modality_changed"
    DELISTED = "delisted"
    RELISTED = "relisted"


class BankListing(UUIDPrimaryKey, Timestamps, DemoFlag, Base):
    __tablename__ = "bank_listings"
    __table_args__ = (
        UniqueConstraint("source", "external_id", name="uq_bank_listings_source_external_id"),
        Index("ix_bank_listings_status_neighborhood", "status", "neighborhood_id"),
        Index("ix_bank_listings_status_city", "status", "state", "city_slug"),
    )

    source: Mapped[BankSource] = mapped_column(str_enum(BankSource, 16))
    external_id: Mapped[str] = mapped_column(String(20))
    status: Mapped[BankListingStatus] = mapped_column(str_enum(BankListingStatus, 16))
    modality: Mapped[SaleModality] = mapped_column(str_enum(SaleModality, 24))
    modality_raw: Mapped[str] = mapped_column(String(60))
    property_type: Mapped[BankPropertyType] = mapped_column(str_enum(BankPropertyType, 16))
    property_type_raw: Mapped[str] = mapped_column(String(60))
    # Location as the bank wrote it
    state: Mapped[str] = mapped_column(String(2))
    city_name: Mapped[str] = mapped_column(String(80))
    city_slug: Mapped[str] = mapped_column(String(80))
    neighborhood_raw: Mapped[str | None] = mapped_column(String(120))
    address_raw: Mapped[str] = mapped_column(String(300))
    street_number: Mapped[int | None]
    cep: Mapped[str | None] = mapped_column(String(8))
    # Location in Casvitta's places (market data)
    city_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("market_cities.id", ondelete="SET NULL")
    )
    neighborhood_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("market_neighborhoods.id", ondelete="SET NULL")
    )
    street_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("market_streets.id", ondelete="SET NULL")
    )
    building_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("market_buildings.id", ondelete="SET NULL")
    )
    match_level: Mapped[MatchLevel | None] = mapped_column(str_enum(MatchLevel, 24))
    # Prices (cents). For Leilão SFI the list price is the 1st-auction minimum.
    list_price_cents: Mapped[int] = mapped_column(BigInteger)
    appraisal_cents: Mapped[int] = mapped_column(BigInteger)
    min_price_1st_cents: Mapped[int | None] = mapped_column(BigInteger)
    min_price_2nd_cents: Mapped[int | None] = mapped_column(BigInteger)
    # The price compared with the estimate: the 2nd-auction minimum for Leilão SFI (None until
    # the detail page is read), the list price otherwise. Stored for filtering and sorting.
    compared_price_cents: Mapped[int | None] = mapped_column(BigInteger)
    # Property
    area_total_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    area_private_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    area_land_m2: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    area_suspect: Mapped[bool] = mapped_column(default=False)
    bedrooms: Mapped[int | None] = mapped_column(SmallInteger)
    parking: Mapped[int | None] = mapped_column(SmallInteger)
    # Sale conditions. None = not informed ("Não informado"); never inferred.
    financing_accepted: Mapped[bool | None]
    accepts_fgts: Mapped[bool | None]
    cash_only: Mapped[bool | None]
    condo_debt_rule: Mapped[str | None] = mapped_column(Text)
    tax_debt_rule: Mapped[str | None] = mapped_column(Text)
    events: Mapped[list[dict[str, str]]] = mapped_column(JSONType, default=list)
    # First event not yet past when the detail page was read (else the last one): sorting only.
    next_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    edital_url: Mapped[str | None] = mapped_column(String(300))
    detail_url: Mapped[str] = mapped_column(String(300))
    municipal_registration: Mapped[str | None] = mapped_column(String(40))
    failed_auctions_registered: Mapped[bool | None]
    photo_count: Mapped[int | None] = mapped_column(SmallInteger)
    detail_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Casvitta paid-price estimate (ITBI), recomputed when the market data window moves
    estimate_center_cents: Mapped[int | None] = mapped_column(BigInteger)
    estimate_low_cents: Mapped[int | None] = mapped_column(BigInteger)
    estimate_high_cents: Mapped[int | None] = mapped_column(BigInteger)
    estimate_confidence: Mapped[EstimateConfidence | None] = mapped_column(
        str_enum(EstimateConfidence, 8)
    )
    estimate_comparables: Mapped[int | None]
    estimate_basis: Mapped[str | None] = mapped_column(String(24))
    estimate_window_end: Mapped[date | None] = mapped_column(Date)
    # Lifecycle
    first_seen_on: Mapped[date] = mapped_column(Date)
    last_seen_on: Mapped[date] = mapped_column(Date, index=True)
    delisted_on: Mapped[date | None] = mapped_column(Date)


class BankListingEvent(UUIDPrimaryKey, Base):
    """What changed between two daily lists (price history, modality moves, delistings)."""

    __tablename__ = "bank_listing_events"

    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bank_listings.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[BankListingEventKind] = mapped_column(str_enum(BankListingEventKind, 24))
    occurred_on: Mapped[date] = mapped_column(Date)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)  # before / after

    listing: Mapped[BankListing] = relationship(lazy="raise")


class BankListSnapshot(UUIDPrimaryKey, Base):
    """One downloaded list: when, how big, and what the sync did with it."""

    __tablename__ = "bank_list_snapshots"
    __table_args__ = (Index("ix_bank_list_snapshots_source_day", "source", "snapshot_on"),)

    source: Mapped[BankSource] = mapped_column(str_enum(BankSource, 16))
    snapshot_on: Mapped[date] = mapped_column(Date)
    generated_on: Mapped[date | None] = mapped_column(Date)
    last_modified: Mapped[str | None] = mapped_column(String(40))
    rows: Mapped[int]
    applied: Mapped[bool] = mapped_column(default=False)
    report: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
