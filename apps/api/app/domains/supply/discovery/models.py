"""Portal stock observations: one row per portal listing, refreshed by each discovery run."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.models import UUIDPrimaryKey


class PortalStockObservation(UUIDPrimaryKey, Base):
    """What a portal's public search shows for a listing: where, which agency, price band.

    No photos, no description, no exact price, no broker names or contacts: only what discovery
    needs (counts of stock per agency × street).
    """

    __tablename__ = "portal_stock_observations"
    __table_args__ = (
        UniqueConstraint("portal", "portal_listing_id", name="uq_portal_stock_listing"),
        Index("ix_portal_stock_street", "street_id", "last_seen_at"),
        Index("ix_portal_stock_agency", "agency_prospect_id", "last_seen_at"),
    )

    portal: Mapped[str] = mapped_column(String(30))  # zap, vivareal, olx, quintoandar, imovelweb
    portal_listing_id: Mapped[str] = mapped_column(String(80))
    transaction: Mapped[str] = mapped_column(String(8))  # sale, rent
    price_band: Mapped[str | None] = mapped_column(String(20))  # "500-750k", "3-5k/mes"
    street_raw: Mapped[str | None] = mapped_column(String(200))
    neighborhood_raw: Mapped[str | None] = mapped_column(String(120))
    street_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("market_streets.id", ondelete="SET NULL")
    )
    neighborhood_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("market_neighborhoods.id", ondelete="SET NULL")
    )
    match_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    agency_name: Mapped[str | None] = mapped_column(String(200))
    agency_creci: Mapped[str | None] = mapped_column(String(20))
    agency_profile_url: Mapped[str | None] = mapped_column(String(500))
    agency_prospect_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("prospects.id", ondelete="SET NULL")
    )
    agency_match: Mapped[str] = mapped_column(String(12), default="none")  # creci, name, none
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("scrape_runs.id", ondelete="SET NULL")
    )
