"""Casvitta Viagens: destinations, their regions and events, and the peak dates.

Platform-level reference tables (no workspace), like the market data: every host's stays point at
them. `uf` + city slug are the dimensions used everywhere (routes, aggregates, analytics).
Destination content (how to get there, regions, events) is curated; demo content carries is_demo.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.models import DemoFlag, Timestamps, UUIDPrimaryKey, WorkspaceScoped, str_enum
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


# --- Hosts and stays (TR-B) ----------------------------------------------------------------------


class HostKind(StrEnum):
    OWNER = "owner"  # individual owner
    INN_HOTEL = "inn_hotel"  # pousada or hotel: needs CNPJ and a valid Cadastur
    MANAGER = "manager"  # vacation-rental management company (CNPJ)
    BROKER = "broker"  # broker or agency (CRECI, rule 1)


class CheckStatus(StrEnum):
    """Verification status of one document or check. Guests only ever see the badges."""

    PENDING = "pending"
    IN_REVIEW = "in_review"
    VALID = "valid"
    INVALID = "invalid"
    NOT_INFORMED = "not_informed"


class Host(UUIDPrimaryKey, Timestamps, WorkspaceScoped, DemoFlag, Base):
    """Who lists stays: one per account or company. Verification is per document; the documents
    themselves are private files (TR-C) and never reach a public page."""

    __tablename__ = "hosts"
    __table_args__ = (UniqueConstraint("workspace_id", name="uq_hosts_workspace"),)

    kind: Mapped[HostKind] = mapped_column(str_enum(HostKind, 16))
    # Shown on cards: the person's or the company's public name.
    display_name: Mapped[str] = mapped_column(String(160))
    # Booking requests go here (E.164), through Casvitta's WhatsApp and the conversations inbox.
    whatsapp_e164: Mapped[str | None] = mapped_column(String(20))
    identity_status: Mapped[CheckStatus] = mapped_column(
        str_enum(CheckStatus, 16, name="host_identity_status"), default=CheckStatus.PENDING
    )
    ownership_status: Mapped[CheckStatus] = mapped_column(
        str_enum(CheckStatus, 16, name="host_ownership_status"), default=CheckStatus.NOT_INFORMED
    )
    cnpj: Mapped[str | None] = mapped_column(String(14))  # digits only
    cnpj_status: Mapped[CheckStatus] = mapped_column(
        str_enum(CheckStatus, 16, name="host_cnpj_status"), default=CheckStatus.NOT_INFORMED
    )
    cadastur_number: Mapped[str | None] = mapped_column(String(40))
    cadastur_expires_on: Mapped[date | None] = mapped_column(Date)
    cadastur_status: Mapped[CheckStatus] = mapped_column(
        str_enum(CheckStatus, 16, name="host_cadastur_status"), default=CheckStatus.NOT_INFORMED
    )
    # Brokers: the CRECI check is the existing one (broker_profiles.creci_verified_at).
    broker_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("broker_profiles.id", ondelete="SET NULL")
    )
    # Sent for review (the onboarding's verification step); the staff queue orders by it.
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The last staff decision that was not "valid", shown to the host.
    review_reason: Mapped[str | None] = mapped_column(String(500))


class BookingMode(StrEnum):
    WHATSAPP_REQUEST = "whatsapp_request"
    PROTECTED = "protected"  # payments are deferred: never set in this milestone


class StayKind(StrEnum):
    HOUSE = "house"
    CHALET = "chalet"
    APARTMENT = "apartment"
    STUDIO = "studio"
    ROOM = "room"  # a room in a pousada or hotel


class StayStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    PAUSED = "paused"


class CondoStatement(StrEnum):
    """The host's declaration about the condominium and short-term rental (TP3)."""

    ALLOWS = "allows"
    FORBIDS = "forbids"
    NOT_APPLICABLE = "not_applicable"  # not in a condominium
    NOT_INFORMED = "not_informed"


class CancellationPolicy(StrEnum):
    FLEXIBLE = "flexible"
    MODERATE = "moderate"
    STRICT = "strict"


class Stay(UUIDPrimaryKey, Timestamps, WorkspaceScoped, DemoFlag, Base):
    __tablename__ = "stays"
    __table_args__ = (
        UniqueConstraint("code", name="uq_stays_code"),
        Index("ix_stays_destination_status", "destination_id", "status"),
    )

    code: Mapped[str] = mapped_column(String(16))  # "CV-U124": opaque, public
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hosts.id", ondelete="CASCADE"))
    # A broker's existing property can get a Temporada mode (TB1).
    property_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("properties.id", ondelete="SET NULL")
    )
    destination_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("destinations.id"))
    region_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("destination_regions.id", ondelete="SET NULL")
    )
    status: Mapped[StayStatus] = mapped_column(str_enum(StayStatus, 16), default=StayStatus.DRAFT)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    kind: Mapped[StayKind] = mapped_column(str_enum(StayKind, 16))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    capacity: Mapped[int] = mapped_column(SmallInteger)
    bedrooms: Mapped[int] = mapped_column(SmallInteger)
    bathrooms: Mapped[int] = mapped_column(SmallInteger)
    parking: Mapped[int] = mapped_column(SmallInteger, default=0)
    beach_distance_m: Mapped[int | None] = mapped_column(Integer)
    # Keys from AMENITIES (schemas): fireplace, pool, breakfast, beachfront, wifi, bbq, sea_view…
    amenities: Mapped[list[str]] = mapped_column(JSONType, default=list)
    checkin_time: Mapped[time] = mapped_column(Time, default=time(14))
    checkout_time: Mapped[time] = mapped_column(Time, default=time(11))
    max_pets: Mapped[int] = mapped_column(SmallInteger, default=0)  # 0 = no pets
    parties_allowed: Mapped[bool] = mapped_column(default=False)
    quiet_from: Mapped[time | None] = mapped_column(Time)
    quiet_to: Mapped[time | None] = mapped_column(Time)
    cleaning_fee_cents: Mapped[int | None] = mapped_column(Integer)
    deposit_cents: Mapped[int | None] = mapped_column(Integer)
    deposit_return_days: Mapped[int | None] = mapped_column(SmallInteger)
    # Null means "Não informado" on the page; never assumed to be zero.
    tourism_tax_cents: Mapped[int | None] = mapped_column(Integer)
    cancellation_policy: Mapped[CancellationPolicy | None] = mapped_column(
        str_enum(CancellationPolicy, 16)
    )
    booking_mode: Mapped[BookingMode] = mapped_column(
        str_enum(BookingMode, 24), default=BookingMode.WHATSAPP_REQUEST
    )
    condo_statement: Mapped[CondoStatement] = mapped_column(
        str_enum(CondoStatement, 16), default=CondoStatement.NOT_INFORMED
    )
    # Month of the assembly or convention the host declared (TP3: "assembleia de 03/2025").
    condo_statement_on: Mapped[date | None] = mapped_column(Date)
    # Opaque token of the iCal export (/ical/{token}.ics): the code alone is guessable.
    ical_token: Mapped[str | None] = mapped_column(String(40), unique=True)
    # Approximate point for the map ("sem endereço exato"): never the exact address.
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))

    host: Mapped[Host] = relationship()
    destination: Mapped[Destination] = relationship()
    region: Mapped[DestinationRegion | None] = relationship()
    rate_periods: Mapped[list[StayRatePeriod]] = relationship(
        back_populates="stay", cascade="all, delete-orphan"
    )


class RateKind(StrEnum):
    BASE = "base"  # every night not covered by another period
    WEEKDAYS = "weekdays"  # e.g. Friday and Saturday nights
    SEASON = "season"  # a date range, nightly price
    PACKAGE = "package"  # a date range sold whole for one price (Réveillon)


class StayRatePeriod(UUIDPrimaryKey, Timestamps, WorkspaceScoped, Base):
    __tablename__ = "stay_rate_periods"

    stay_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stays.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[RateKind] = mapped_column(str_enum(RateKind, 16))
    # Night dates (the check-out day is not a night). SEASON and PACKAGE: starts_on..ends_on is
    # the range of check-in nights plus the check-out day (ends_on exclusive).
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    # WEEKDAYS: ISO weekdays of the nights (5 = Friday, 6 = Saturday).
    weekdays: Mapped[list[int] | None] = mapped_column(JSONType)
    nightly_cents: Mapped[int | None] = mapped_column(Integer)
    package_cents: Mapped[int | None] = mapped_column(Integer)
    min_nights: Mapped[int] = mapped_column(SmallInteger, default=1)

    stay: Mapped[Stay] = relationship(back_populates="rate_periods")


class BlockSource(StrEnum):
    CASVITTA = "casvitta"  # an accepted request held or confirmed here
    ICAL = "ical"  # imported from another platform's calendar (TB3)
    OWNER = "owner"  # blocked by hand


class StayCalendarBlock(UUIDPrimaryKey, Timestamps, WorkspaceScoped, Base):
    """Nights a stay is not free: starts_on is the first night, ends_on the check-out day."""

    __tablename__ = "stay_calendar_blocks"
    __table_args__ = (Index("ix_stay_calendar_blocks_stay_dates", "stay_id", "starts_on"),)

    stay_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stays.id", ondelete="CASCADE"))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    source: Mapped[BlockSource] = mapped_column(str_enum(BlockSource, 16))
    # "airbnb", "booking"… for iCal blocks, and the feed they came from (replaced on each read).
    platform: Mapped[str | None] = mapped_column(String(40))
    ical_feed_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ical_feeds.id", ondelete="CASCADE"), index=True
    )
    external_uid: Mapped[str | None] = mapped_column(String(255))
    # A 24 h hold after the host accepts a request (TB2); null when confirmed.
    hold_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    booking_request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("booking_requests.id", ondelete="CASCADE")
    )


class RequestStatus(StrEnum):
    NEW = "new"
    CONTRACT_SENT = "contract_sent"
    DEPOSIT_REGISTERED = "deposit_registered"
    DECLINED = "declined"
    CONFLICT = "conflict"
    EXPIRED = "expired"


class BookingRequest(UUIDPrimaryKey, Timestamps, WorkspaceScoped, DemoFlag, Base):
    """A guest's request in WhatsApp-request mode. The guest and the host agree on the contract and
    the deposit between them; Casvitta takes no payment."""

    __tablename__ = "booking_requests"
    __table_args__ = (UniqueConstraint("code", name="uq_booking_requests_code"),)

    code: Mapped[str] = mapped_column(String(16))  # "VP-7K2M": opaque, public
    stay_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stays.id", ondelete="CASCADE"), index=True
    )
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"))
    lead_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("leads.id", ondelete="SET NULL"))
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL")
    )
    checkin: Mapped[date] = mapped_column(Date)
    checkout: Mapped[date] = mapped_column(Date)
    adults: Mapped[int] = mapped_column(SmallInteger)
    children: Mapped[int] = mapped_column(SmallInteger, default=0)
    total_cents: Mapped[int] = mapped_column(Integer)
    deposit_cents: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[RequestStatus] = mapped_column(
        str_enum(RequestStatus, 24), default=RequestStatus.NEW
    )
    # Where the request came from (page path, never personal data).
    origin: Mapped[str | None] = mapped_column(String(200))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Conflict: which platform holds the dates ("airbnb"); decline: the host's reason.
    status_reason: Mapped[str | None] = mapped_column(String(300))


# --- Host side (TR-C) ---------------------------------------------------------------------------


class HostDocumentKind(StrEnum):
    IDENTITY = "identity"  # the responsible person's ID
    OWNERSHIP = "ownership"  # deed, IPTU or lease that allows subletting (owners)
    CNPJ_CARD = "cnpj_card"  # comprovante de inscrição (optional: the CNPJ is checked at Receita)
    CADASTUR = "cadastur"  # certificate (pousadas and hotels)
    OPERATING_LICENSE = "operating_license"  # alvará (optional)
    MANAGEMENT_CONTRACT = "management_contract"  # managers: contract with the owners


class HostDocument(UUIDPrimaryKey, Timestamps, WorkspaceScoped, Base):
    """A private file the host sent for verification. Never public: staff open it through an
    audited endpoint; guests only see the badges."""

    __tablename__ = "host_documents"

    host_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hosts.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[HostDocumentKind] = mapped_column(str_enum(HostDocumentKind, 24))
    storage_key: Mapped[str] = mapped_column(String(300))
    filename: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)


class HostCheck(StrEnum):
    """What staff decide on (each maps to a status column on hosts)."""

    IDENTITY = "identity"
    OWNERSHIP = "ownership"
    CNPJ = "cnpj"
    CADASTUR = "cadastur"


class IcalPlatform(StrEnum):
    AIRBNB = "airbnb"
    BOOKING = "booking"
    OTHER = "other"


class IcalStatus(StrEnum):
    PENDING = "pending"  # saved, not read yet
    OK = "ok"
    ERROR = "error"


class IcalFeed(UUIDPrimaryKey, Timestamps, WorkspaceScoped, Base):
    """A calendar imported from another platform (TB3). Read every 15 min and again right before
    a request is accepted; only busy dates come through (no prices, no messages)."""

    __tablename__ = "ical_feeds"
    __table_args__ = (UniqueConstraint("stay_id", "url", name="uq_ical_feeds_stay_url"),)

    stay_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stays.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[IcalPlatform] = mapped_column(str_enum(IcalPlatform, 16))
    url: Mapped[str] = mapped_column(String(1000))
    status: Mapped[IcalStatus] = mapped_column(str_enum(IcalStatus, 16), default=IcalStatus.PENDING)
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The reason of the last failure (HTTP status, not a calendar), for the host.
    error: Mapped[str | None] = mapped_column(String(200))
