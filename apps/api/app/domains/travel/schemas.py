"""API shapes for Casvitta Viagens. Copy (pt-BR) lives in the web message catalog, not here."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domains.interest.schemas import normalize_br_phone
from app.domains.travel.models import (
    BlockSource,
    BookingMode,
    CancellationPolicy,
    CheckStatus,
    CondoStatement,
    DestinationKind,
    HostCheck,
    HostDocumentKind,
    HostKind,
    IcalPlatform,
    IcalStatus,
    MacroRegion,
    PriceEffect,
    RateKind,
    RequestStatus,
    StayKind,
    StayStatus,
)


class AirportOut(BaseModel):
    iata: str
    name: str
    distance_km: int


class DestinationCard(BaseModel):
    state: str
    slug: str
    name: str
    kind: DestinationKind
    macro_region: MacroRegion
    # Published stays from verified hosts (0 until hosts list there).
    stays_count: int
    # Shown only when at least travel_median_min_n stays are behind it; else null.
    nightly_median_cents: int | None
    has_content: bool
    is_demo: bool


class PeakDateOut(BaseModel):
    key: str
    name: str
    year: int
    starts_on: date
    ends_on: date
    # Verified stays free for the whole window; null until the count is meaningful.
    free_stays_count: int | None


class TravelHome(BaseModel):
    """Everything /viajar shows. `destinations` also feeds TripSearch's suggestions."""

    destinations: list[DestinationCard]
    trending: list[DestinationCard]
    peak_dates: list[PeakDateOut]
    median_min_n: int


# --- Destination, results, peak dates and stays (TR-B) -------------------------------------------

SourceKind = Literal["verified_host", "inn_cadastur", "owner", "manager", "partner"]
AvailabilityState = Literal["available", "last_dates", "free_from", "unavailable"]
# Amenity keys a stay can list; the web has the labels.
AMENITIES = (
    "fireplace",
    "pool",
    "breakfast",
    "beachfront",
    "sea_view",
    "wifi",
    "bbq",
    "air_conditioning",
    "kitchen",
    "garden",
)


class TravelPlaceRef(BaseModel):
    slug: str
    name: str


class DestinationRef(BaseModel):
    state: str
    slug: str
    name: str
    kind: DestinationKind


class AccessOut(BaseModel):
    airports: list[AirportOut]
    bus: str | None


class RegionOut(BaseModel):
    slug: str
    name: str
    profile: str
    stays_count: int
    nightly_median_cents: int | None
    is_demo: bool


class MonthMedian(BaseModel):
    month: int  # 1–12
    nightly_median_cents: int | None
    n: int


class EventOut(BaseModel):
    name: str
    months: list[int]
    price_effect: PriceEffect
    is_demo: bool


class QuoteLineOut(BaseModel):
    name: str
    kind: Literal["nightly", "package"]
    nights: int
    unit_cents: int
    amount_cents: int


class QuoteOut(BaseModel):
    checkin: date
    checkout: date
    nights: int
    guests: int
    lines: list[QuoteLineOut]
    lodging_cents: int
    cleaning_cents: int | None
    tourism_tax_cents: int | None
    total_cents: int
    deposit_cents: int | None


class QuoteProblem(BaseModel):
    """Why the dates cannot be quoted (the web turns it into a sentence)."""

    code: Literal[
        "invalid_dates",
        "too_many_guests",
        "no_rate",
        "package_partial",
        "min_nights",
        "dates_taken",
    ]
    min_nights: int | None = None
    package: str | None = None
    package_starts_on: date | None = None
    package_ends_on: date | None = None
    capacity: int | None = None


class HostOut(BaseModel):
    display_name: str
    kind: HostKind
    source_kind: SourceKind
    verified: bool
    # Broker hosts only (rule 1): "CRECI-SP 000.000-F".
    creci: str | None


class StayCard(BaseModel):
    code: str
    title: str
    kind: StayKind
    destination: DestinationRef
    region: TravelPlaceRef | None
    bedrooms: int
    capacity: int
    amenities: list[str]
    accepts_pets: bool
    host: HostOut
    booking_mode: BookingMode
    # Without dates: the lowest nightly price. With dates: the quote, or why not.
    from_nightly_cents: int | None
    quote: QuoteOut | None
    sponsored: bool
    availability: AvailabilityState | None
    free_from: date | None
    latitude: float | None
    longitude: float | None
    is_demo: bool


class AlternativeDates(BaseModel):
    checkin: date
    checkout: date
    available_count: int


class StayResults(BaseModel):
    destination: DestinationRef
    checkin: date | None
    checkout: date | None
    guests: int
    filters: list[str]
    # Verified stays matching the search (free on the dates, when given).
    results_count: int
    verified_count: int
    items: list[StayCard]
    # Zero free stays on the dates: nearby windows with at least one free stay.
    alternatives: list[AlternativeDates]
    indexable: bool


class PeakStayItem(BaseModel):
    card: StayCard
    availability: AvailabilityState
    free_from: date | None
    # The package for the window when there is one ("R$ 6.900 / pacote 6 noites").
    package_cents: int | None
    package_nights: int | None


class PeakDatePage(BaseModel):
    destination: DestinationRef
    peak: PeakDateOut
    available_count: int
    items: list[PeakStayItem]
    indexable: bool


class DestinationPage(BaseModel):
    destination: DestinationRef
    macro_region: MacroRegion
    access: AccessOut | None
    stays_count: int
    nightly_median_cents: int | None
    median_n: int
    # The two months with the highest median (only when medians show).
    busiest_months: list[int]
    regions: list[RegionOut]
    months: list[MonthMedian]
    events: list[EventOut]
    stays: list[StayCard]
    peak_dates: list[PeakDateOut]
    nearby: list[DestinationRef]
    median_min_n: int
    indexable: bool
    is_demo: bool


class RatePeriodOut(BaseModel):
    name: str
    kind: RateKind
    nightly_cents: int | None
    package_cents: int | None
    starts_on: date | None
    ends_on: date | None
    weekdays: list[int] | None
    min_nights: int


class BlockedRange(BaseModel):
    starts_on: date
    ends_on: date  # check-out day (exclusive)


class StayDetail(BaseModel):
    card: StayCard
    description: str
    bathrooms: int
    parking: int
    beach_distance_m: int | None
    checkin_time: str  # "14h"
    checkout_time: str
    max_pets: int
    parties_allowed: bool
    quiet_from: str | None
    quiet_to: str | None
    cleaning_fee_cents: int | None
    deposit_cents: int | None
    deposit_return_days: int | None
    tourism_tax_cents: int | None
    cancellation_policy: CancellationPolicy | None
    condo_statement: CondoStatement
    condo_statement_on: date | None
    rate_periods: list[RatePeriodOut]
    blocked: list[BlockedRange]
    quote_problem: QuoteProblem | None
    # Requests are blocked until the host is verified (VG13).
    requests_open: bool
    indexable: bool


class StayRequestIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    phone: str
    checkin: date
    checkout: date
    adults: int = Field(ge=1, le=30)
    children: int = Field(default=0, ge=0, le=30)
    # "Aceito que o anfitrião e a Casvitta me chamem no WhatsApp sobre este pedido" (unchecked).
    consent_whatsapp: bool
    consent_text: str = Field(min_length=10, max_length=2000)
    page_url: str = Field(max_length=300)

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        return normalize_br_phone(value)

    @model_validator(mode="after")
    def _consent(self) -> StayRequestIn:
        if not self.consent_whatsapp:
            raise ValueError("consent is required to send the request")
        return self


class StayRequestOut(BaseModel):
    code: str
    stay_code: str
    checkin: date
    checkout: date
    guests: int
    total_cents: int
    # wa.me link to the host with the code, dates and guests already written.
    whatsapp_url: str


class RequestSummary(BaseModel):
    """The "pedido enviado" page: no guest data, only the stay and the dates."""

    code: str
    stay: StayCard
    checkin: date
    checkout: date
    guests: int
    total_cents: int
    status: RequestStatus
    whatsapp_url: str


class SitemapDestination(BaseModel):
    state: str
    slug: str
    peaks: list[str]  # peak-date keys whose page is indexable


class TravelSitemap(BaseModel):
    """What the travel sitemaps list: indexable pages only (TRAVEL_PLAN.md §5)."""

    destinations: list[SitemapDestination]
    stays: list[str]  # stay codes (published, host verified)


# --- Host side (TR-C) ---------------------------------------------------------------------------

_DIGITS = re.compile(r"\D")
_TIME = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def normalize_cnpj(value: str) -> str:
    """'12.345.678/0001-95' -> '12345678000195'. Raises ValueError on a wrong check digit."""
    digits = _DIGITS.sub("", value)
    if len(digits) != 14 or len(set(digits)) == 1:
        raise ValueError("invalid_cnpj")
    for size in (12, 13):
        weights = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2][-size:]
        total = sum(int(d) * w for d, w in zip(digits[:size], weights, strict=True))
        check = 11 - total % 11
        if (0 if check >= 10 else check) != int(digits[size]):
            raise ValueError("invalid_cnpj")
    return digits


class HostIn(BaseModel):
    kind: HostKind
    display_name: str = Field(min_length=2, max_length=160)
    whatsapp: str
    cnpj: str | None = None
    cadastur_number: str | None = Field(default=None, max_length=40)
    cadastur_expires_on: date | None = None

    @field_validator("whatsapp")
    @classmethod
    def _phone(cls, value: str) -> str:
        return normalize_br_phone(value)

    @field_validator("cnpj")
    @classmethod
    def _cnpj(cls, value: str | None) -> str | None:
        return normalize_cnpj(value) if value else None

    @model_validator(mode="after")
    def _company(self) -> HostIn:
        if self.kind in (HostKind.INN_HOTEL, HostKind.MANAGER) and not self.cnpj:
            raise ValueError("cnpj_required")
        if self.kind == HostKind.INN_HOTEL and not (
            self.cadastur_number and self.cadastur_expires_on
        ):
            raise ValueError("cadastur_required")
        return self


class HostDocumentOut(BaseModel):
    id: uuid.UUID
    kind: HostDocumentKind
    filename: str
    size_bytes: int
    uploaded_at: datetime


class HostChecksOut(BaseModel):
    """What the host sees in the verification step. CRECI comes from the broker profile."""

    identity: CheckStatus
    ownership: CheckStatus
    cnpj: CheckStatus
    cadastur: CheckStatus
    creci: CheckStatus


class HostPrivateOut(BaseModel):
    kind: HostKind
    display_name: str
    whatsapp_e164: str | None
    cnpj: str | None
    cadastur_number: str | None
    cadastur_expires_on: date | None
    creci: str | None
    checks: HostChecksOut
    # The checks this kind needs (owner: identity + ownership…).
    required: list[HostCheck]
    # Documents still to send before submitting.
    missing_documents: list[HostDocumentKind]
    documents: list[HostDocumentOut]
    submitted_at: datetime | None
    review_reason: str | None
    verified: bool
    source_kind: SourceKind


class StayIn(BaseModel):
    """Create (all required fields) or update (PATCH: only what is sent)."""

    destination_state: str = Field(min_length=2, max_length=2)
    destination_slug: str = Field(min_length=2, max_length=80)
    region_slug: str | None = Field(default=None, max_length=80)
    kind: StayKind
    title: str = Field(min_length=5, max_length=160)
    description: str = Field(default="", max_length=4000)
    capacity: int = Field(ge=1, le=40)
    bedrooms: int = Field(ge=0, le=40)
    bathrooms: int = Field(ge=0, le=40)
    parking: int = Field(default=0, ge=0, le=20)
    beach_distance_m: int | None = Field(default=None, ge=0, le=100_000)
    amenities: list[str] = Field(default_factory=list, max_length=20)
    checkin_time: str = "14:00"
    checkout_time: str = "11:00"
    max_pets: int = Field(default=0, ge=0, le=10)
    parties_allowed: bool = False
    quiet_from: str | None = None
    quiet_to: str | None = None
    cleaning_fee_cents: int | None = Field(default=None, ge=0)
    deposit_cents: int | None = Field(default=None, ge=0)
    deposit_return_days: int | None = Field(default=None, ge=0, le=60)
    tourism_tax_cents: int | None = Field(default=None, ge=0)
    cancellation_policy: CancellationPolicy | None = None
    condo_statement: CondoStatement = CondoStatement.NOT_INFORMED
    condo_statement_on: date | None = None

    @field_validator("checkin_time", "checkout_time", "quiet_from", "quiet_to")
    @classmethod
    def _time(cls, value: str | None) -> str | None:
        if value is not None and not _TIME.match(value):
            raise ValueError("invalid_time")
        return value

    @field_validator("amenities")
    @classmethod
    def _amenities(cls, value: list[str]) -> list[str]:
        unknown = [a for a in value if a not in AMENITIES]
        if unknown:
            raise ValueError("invalid_amenity")
        return sorted(set(value))


class RatePeriodIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    kind: RateKind
    nightly_cents: int | None = Field(default=None, ge=1_000, le=10_000_000)
    package_cents: int | None = Field(default=None, ge=1_000, le=100_000_000)
    starts_on: date | None = None
    ends_on: date | None = None
    weekdays: list[int] | None = None
    min_nights: int = Field(default=1, ge=1, le=60)

    @model_validator(mode="after")
    def _by_kind(self) -> RatePeriodIn:
        dated = self.kind in (RateKind.SEASON, RateKind.PACKAGE)
        if dated and not (self.starts_on and self.ends_on and self.ends_on > self.starts_on):
            raise ValueError("dates_required")
        if self.kind == RateKind.PACKAGE and self.package_cents is None:
            raise ValueError("package_price_required")
        if self.kind != RateKind.PACKAGE and self.nightly_cents is None:
            raise ValueError("nightly_price_required")
        if self.kind == RateKind.WEEKDAYS and not (
            self.weekdays and set(self.weekdays) <= set(range(1, 8))
        ):
            raise ValueError("weekdays_required")
        return self


class RatesIn(BaseModel):
    periods: list[RatePeriodIn] = Field(max_length=30)

    @model_validator(mode="after")
    def _one_base(self) -> RatesIn:
        if sum(1 for p in self.periods if p.kind == RateKind.BASE) != 1:
            raise ValueError("one_base_rate")
        return self


class BlockIn(BaseModel):
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def _order(self) -> BlockIn:
        if self.ends_on <= self.starts_on:
            raise ValueError("invalid_dates")
        return self


class HostBlockOut(BaseModel):
    id: uuid.UUID
    starts_on: date
    ends_on: date
    source: BlockSource
    platform: str | None
    # A request's hold or confirmation: its code (the guest's first name is in Pedidos).
    request_code: str | None
    hold_until: datetime | None


class IcalFeedIn(BaseModel):
    platform: IcalPlatform
    url: str = Field(min_length=12, max_length=1000)

    @field_validator("url")
    @classmethod
    def _https(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("https://"):
            raise ValueError("https_required")
        return value


class IcalFeedOut(BaseModel):
    id: uuid.UUID
    platform: IcalPlatform
    url: str
    status: IcalStatus
    last_read_at: datetime | None
    error: str | None


PublishBlocker = Literal[
    "host_unverified",
    "host_whatsapp_missing",
    "base_rate_missing",
    "description_missing",
    "publishing_paused",
]


class HostStayOut(BaseModel):
    code: str
    status: StayStatus
    published_at: datetime | None
    destination: DestinationRef
    region: TravelPlaceRef | None
    details: StayIn
    rate_periods: list[RatePeriodOut]
    blocks: list[HostBlockOut]
    feeds: list[IcalFeedOut]
    # Path of the iCal export to paste on Airbnb or Booking (/ical/{token}.ics).
    ical_export_path: str
    publish_blockers: list[PublishBlocker]
    is_demo: bool


class HostStaySummary(BaseModel):
    code: str
    title: str
    status: StayStatus
    destination: DestinationRef
    open_requests: int


class RequestChecks(BaseModel):
    dates_free: bool
    within_capacity: bool
    minimum_ok: bool


class HostRequestOut(BaseModel):
    code: str
    stay_code: str
    stay_title: str
    guest_name: str
    checkin: date
    checkout: date
    nights: int
    adults: int
    children: int
    total_cents: int
    deposit_cents: int | None
    status: RequestStatus
    status_reason: str | None
    created_at: datetime
    responded_at: datetime | None
    hold_until: datetime | None
    conversation_id: uuid.UUID | None
    checks: RequestChecks
    is_demo: bool


class DeclineIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class ProposeDatesIn(BaseModel):
    checkin: date
    checkout: date

    @model_validator(mode="after")
    def _order(self) -> ProposeDatesIn:
        if self.checkout <= self.checkin:
            raise ValueError("invalid_dates")
        return self


class RespondOut(BaseModel):
    request: HostRequestOut
    # For GA4 respond_booking_request (minutes from the request to the first answer).
    response_minutes: int


class HostDashboard(BaseModel):
    stays_count: int
    published_count: int
    # Busy nights ÷ nights of the next 30 days, over published stays (null without stays).
    occupancy_pct: int | None
    # Average nightly price of confirmed requests in the next 30 days (null without any).
    average_nightly_cents: int | None
    unanswered_count: int
    median_response_minutes: int | None
    upcoming: list[HostRequestOut]


class HostDestinationOut(BaseModel):
    """Destinations a host can list in (with their regions), before and after the launch."""

    state: str
    slug: str
    name: str
    kind: DestinationKind
    regions: list[TravelPlaceRef]
