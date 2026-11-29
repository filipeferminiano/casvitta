"""Platform-level supply tables (not per workspace), following the bank_listings precedent."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String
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
