"""indexed supply (SUP-2): portal_stock_observations (internal discovery counts)

Revision ID: 0035
Revises: 0034
Create Date: 2026-11-29 21:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "portal_stock_observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("portal", sa.String(length=30), nullable=False),
        sa.Column("portal_listing_id", sa.String(length=80), nullable=False),
        sa.Column("transaction", sa.String(length=8), nullable=False),
        sa.Column("price_band", sa.String(length=20), nullable=True),
        sa.Column("street_raw", sa.String(length=200), nullable=True),
        sa.Column("neighborhood_raw", sa.String(length=120), nullable=True),
        sa.Column("street_id", sa.Uuid(), nullable=True),
        sa.Column("neighborhood_id", sa.Uuid(), nullable=True),
        sa.Column("match_confidence", sa.Float(), nullable=False),
        sa.Column("agency_name", sa.String(length=200), nullable=True),
        sa.Column("agency_creci", sa.String(length=20), nullable=True),
        sa.Column("agency_profile_url", sa.String(length=500), nullable=True),
        sa.Column("agency_prospect_id", sa.Uuid(), nullable=True),
        sa.Column("agency_match", sa.String(length=12), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_run_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["street_id"], ["market_streets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["neighborhood_id"], ["market_neighborhoods.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["agency_prospect_id"], ["prospects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["last_run_id"], ["scrape_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("portal", "portal_listing_id", name="uq_portal_stock_listing"),
    )
    op.create_index(
        "ix_portal_stock_street", "portal_stock_observations", ["street_id", "last_seen_at"]
    )
    op.create_index(
        "ix_portal_stock_agency",
        "portal_stock_observations",
        ["agency_prospect_id", "last_seen_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_portal_stock_agency", table_name="portal_stock_observations")
    op.drop_index("ix_portal_stock_street", table_name="portal_stock_observations")
    op.drop_table("portal_stock_observations")
