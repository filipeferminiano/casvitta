"""API shapes for Casvitta Viagens. Copy (pt-BR) lives in the web message catalog, not here."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domains.interest.schemas import normalize_br_phone
from app.domains.travel.models import (
    BookingMode,
    CancellationPolicy,
    CondoStatement,
    DestinationKind,
    HostKind,
    MacroRegion,
    PriceEffect,
    RateKind,
    RequestStatus,
    StayKind,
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
