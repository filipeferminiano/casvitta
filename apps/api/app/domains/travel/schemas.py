"""API shapes for Casvitta Viagens. Copy (pt-BR) lives in the web message catalog, not here."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from app.domains.travel.models import DestinationKind, MacroRegion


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
