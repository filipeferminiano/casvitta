"""Platform-level supply tables (not per workspace), following the bank_listings precedent."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import Timestamps, UUIDPrimaryKey, str_enum


class RobotsStatus(StrEnum):
    UNKNOWN = "unknown"
    ALLOWED = "allowed"
    DISALLOWED = "disallowed"  # skipped, shown in BO35
    BLOCKED = "blocked"  # the site answered with a block or CAPTCHA page


class SourceHealth(StrEnum):
    UNKNOWN = "unknown"
    OK = "ok"
    DEGRADED = "degraded"
    FAILING = "failing"


class SupplySource(UUIDPrimaryKey, Timestamps, Base):
    """One agency website we crawl for listings: how to read it and how it is doing."""

    __tablename__ = "supply_sources"

    domain: Mapped[str] = mapped_column(String(253), unique=True)  # registrable host, lowercase
    agency_prospect_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("prospects.id", ondelete="SET NULL"), index=True
    )
    detected_platform: Mapped[str | None] = mapped_column(String(60))
    # Fingerprint evidence (generator meta, asset hosts, script names, URL patterns).
    platform_signals: Mapped[dict[str, Any]] = mapped_column(JSONB(), default=dict)
    robots_status: Mapped[RobotsStatus] = mapped_column(
        str_enum(RobotsStatus, 16), default=RobotsStatus.UNKNOWN
    )
    robots_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sitemap_urls: Mapped[list[str]] = mapped_column(JSONB(), default=list)
    listing_url_pattern: Mapped[str | None] = mapped_column(String(300))
    last_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scrape_runs.id", ondelete="SET NULL")
    )
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    health: Mapped[SourceHealth] = mapped_column(
        str_enum(SourceHealth, 16), default=SourceHealth.UNKNOWN
    )
    # Kill switch (Admin, audited): a disabled source is left out of the frontier.
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    disabled_reason: Mapped[str | None] = mapped_column(String(300))


class DemandSource(StrEnum):
    API = "api"  # Search Console API, one row per page (and query) per day
    CSV = "csv"  # the "Pages" export uploaded in BO32: one row per page for the whole period


class SeoPageDemand(UUIDPrimaryKey, Base):
    """Search Console clicks and impressions for one of our pages on one day (or CSV period)."""

    __tablename__ = "seo_page_demand"
    __table_args__ = (
        UniqueConstraint("source", "day", "page_url", "query", name="uq_seo_page_demand_row"),
        Index("ix_seo_page_demand_path_day", "page_path", "day"),
        Index("ix_seo_page_demand_day", "day"),
    )

    source: Mapped[DemandSource] = mapped_column(str_enum(DemandSource, 8))
    day: Mapped[date] = mapped_column(Date)  # CSV rows: the last day of the export's period
    period_days: Mapped[int] = mapped_column(SmallInteger, default=1)
    page_url: Mapped[str] = mapped_column(String(600))
    page_path: Mapped[str] = mapped_column(String(500))  # normalized: lowercase, no query string
    query: Mapped[str] = mapped_column(String(300), default="")  # "" = page total
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    ctr: Mapped[float] = mapped_column(Float, default=0.0)
    position: Mapped[float] = mapped_column(Float, default=0.0)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TargetTransaction(StrEnum):
    SALE = "sale"
    RENT = "rent"
    BOTH = "both"  # street hub and price pages: demand for the street without a transaction


class TargetStatus(StrEnum):
    ACTIVE = "active"  # demand above TARGET_MIN_IMPRESSIONS_28D
    MANUAL = "manual"  # added by staff (BO32), kept whatever the demand
    PAUSED = "paused"  # staff stopped crawling and publishing for it


class SupplyTarget(UUIDPrimaryKey, Timestamps, Base):
    """A street (and transaction) that needs supply, recomputed nightly from Search Console."""

    __tablename__ = "supply_targets"
    __table_args__ = (
        UniqueConstraint("street_id", "transaction", name="uq_supply_targets_street_transaction"),
    )

    street_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("market_streets.id", ondelete="CASCADE"), index=True
    )
    transaction: Mapped[TargetTransaction] = mapped_column(str_enum(TargetTransaction, 8))
    impressions_28d: Mapped[int] = mapped_column(Integer, default=0)
    clicks_28d: Mapped[int] = mapped_column(Integer, default=0)
    avg_position: Mapped[float | None] = mapped_column(Float)
    client_live: Mapped[int] = mapped_column(Integer, default=0)
    indexed_live: Mapped[int] = mapped_column(Integer, default=0)
    priority: Mapped[float] = mapped_column(Float, default=0.0)
    priority_components: Mapped[dict[str, Any]] = mapped_column(JSONB(), default=dict)
    status: Mapped[TargetStatus] = mapped_column(str_enum(TargetStatus, 8))
    reason: Mapped[str] = mapped_column(String(200))
    status_changed_by_staff_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("staff_users.id", ondelete="SET NULL")
    )
    computed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
