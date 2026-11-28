"""API shapes for bank listings. Copy (pt-BR) lives in the web message catalog, not here."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.domains.bank_listings.models import (
    BankListingEventKind,
    BankListingStatus,
    BankSource,
    EstimateConfidence,
    MatchLevel,
)
from app.integrations.caixa.parse import BankPropertyType, SaleModality

PriceVsEstimate = Literal["below_range", "within_range", "above_range"]
NoEstimateReason = Literal[
    "not_covered", "kind_not_valued", "no_area", "few_sales", "awaiting_detail", "unmatched"
]


class CountOut(BaseModel):
    key: str
    count: int


class BankPlaceRef(BaseModel):
    slug: str
    name: str


class EstimateOut(BaseModel):
    """Casvitta paid-price estimate (ITBI): only with confidence média or alta."""

    low_cents: int
    center_cents: int
    high_cents: int
    confidence: EstimateConfidence
    comparables: int
    window_end: date
    area_band: str | None  # "50-80": the size band of the comparable sales


class SaleEventOut(BaseModel):
    label: str
    starts_at: datetime


class HistoryItem(BaseModel):
    on: date
    kind: BankListingEventKind
    before: int | str | None  # price in cents or modality key
    after: int | str | None


class MarketSourceOut(BaseModel):
    """Where the estimate comes from (ITBI, Prefeitura de São Paulo)."""

    refreshed_at: datetime | None
    data_through: date | None
    window_end: date


class BankCity(BaseModel):
    state: str
    slug: str
    name: str
    count: int
    estimates_available: bool


class BankListingCard(BaseModel):
    source: BankSource
    external_id: str
    status: BankListingStatus
    modality: SaleModality
    property_type: BankPropertyType
    state: str
    city_name: str
    city_slug: str
    neighborhood: BankPlaceRef | None
    neighborhood_raw: str | None
    address: str
    list_price_cents: int  # Leilão SFI: 1st-auction minimum
    min_price_1st_cents: int | None
    min_price_2nd_cents: int | None
    appraisal_cents: int
    area_m2: Decimal | None  # "área privativa", or total when missing
    area_land_m2: Decimal | None
    bedrooms: int | None
    parking: int | None
    financing_accepted: bool | None  # None: "Não informado"
    next_event: SaleEventOut | None  # next auction / licitação still ahead
    estimate: EstimateOut | None
    # The price compared: 2nd-auction minimum for Leilão SFI (None until the page is read).
    compared_price_cents: int | None
    price_vs_estimate: PriceVsEstimate | None
    no_estimate_reason: NoEstimateReason | None
    detail_url: str  # the bank's own page
    is_demo: bool


class BankListingDetail(BankListingCard):
    area_total_m2: Decimal | None
    area_private_m2: Decimal | None
    accepts_fgts: bool | None
    cash_only: bool | None
    occupancy: None = None  # never published by the bank: always "Não informado"
    condo_debt_rule: str | None
    tax_debt_rule: str | None
    events: list[SaleEventOut]
    edital_url: str | None
    photo_count: int | None
    first_seen_on: date
    last_seen_on: date
    delisted_on: date | None
    history: list[HistoryItem]
    market_source: MarketSourceOut | None


class BankListingPage(BaseModel):
    items: list[BankListingCard]
    total: int
    modality_counts: list[CountOut]  # ignoring the modality filter
    list_generated_on: date | None  # "lista da CAIXA de dd/MM/yyyy"
    estimates_available: bool  # False: city outside our price data
    market_source: MarketSourceOut | None


# --- staff ---------------------------------------------------------------------------------


class SnapshotOut(BaseModel):
    snapshot_on: date
    generated_on: date | None
    rows: int
    applied: bool
    report: dict[str, object]


class JobRunOut(BaseModel):
    status: str
    started_at: datetime
    finished_at: datetime | None
    error: str | None
    details: dict[str, object]


class StaffBankSummary(BaseModel):
    public_enabled: bool  # BANK_LISTINGS_PUBLIC
    active: int
    delisted: int
    by_modality: list[CountOut]
    by_state: list[CountOut]
    match_levels: list[CountOut]  # active listings in covered cities
    confidence: list[CountOut]
    details_read: int
    snapshots: list[SnapshotOut]
    runs: list[JobRunOut]


class StaffBankListing(BaseModel):
    id: uuid.UUID
    source: BankSource
    external_id: str
    status: BankListingStatus
    modality: SaleModality
    property_type: BankPropertyType
    state: str
    city_name: str
    neighborhood_raw: str | None
    address: str
    match_level: MatchLevel | None
    neighborhood: BankPlaceRef | None
    list_price_cents: int
    min_price_2nd_cents: int | None
    appraisal_cents: int
    estimate_center_cents: int | None
    estimate_confidence: EstimateConfidence | None
    estimate_comparables: int | None
    area_suspect: bool
    detail_fetched_at: datetime | None
    last_seen_on: date
    is_demo: bool


class StaffBankListingPage(BaseModel):
    items: list[StaffBankListing]
    total: int
