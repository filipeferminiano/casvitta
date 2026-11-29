"""indexed supply (SUP-0): run kind, scope and manifest hash on scrape_runs; supply_sources

Revision ID: 0033
Revises: 0032
Create Date: 2026-11-29 15:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=16)


def upgrade() -> None:
    op.add_column(
        "scrape_runs",
        sa.Column(
            "kind",
            _enum("scrape_run_kind", "prospecting", "supply", "discovery"),
            nullable=False,
            server_default="prospecting",
        ),
    )
    op.add_column(
        "scrape_runs",
        sa.Column(
            "scope",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column("scrape_runs", sa.Column("manifest_sha256", sa.String(length=64), nullable=True))
    op.create_unique_constraint(
        "uq_scrape_runs_manifest_sha256", "scrape_runs", ["manifest_sha256"]
    )
    op.create_table(
        "supply_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("domain", sa.String(length=253), nullable=False),
        sa.Column("agency_prospect_id", sa.Uuid(), nullable=True),
        sa.Column("detected_platform", sa.String(length=60), nullable=True),
        sa.Column("platform_signals", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "robots_status",
            _enum("robots_status", "unknown", "allowed", "disallowed", "blocked"),
            nullable=False,
        ),
        sa.Column("robots_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sitemap_urls", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("listing_url_pattern", sa.String(length=300), nullable=True),
        sa.Column("last_run_id", sa.Uuid(), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "health",
            _enum("source_health", "unknown", "ok", "degraded", "failing"),
            nullable=False,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("disabled_reason", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["agency_prospect_id"], ["prospects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["last_run_id"], ["scrape_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("domain", name="uq_supply_sources_domain"),
    )
    op.create_index(
        "ix_supply_sources_agency_prospect_id", "supply_sources", ["agency_prospect_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_supply_sources_agency_prospect_id", table_name="supply_sources")
    op.drop_table("supply_sources")
    op.drop_constraint("uq_scrape_runs_manifest_sha256", "scrape_runs", type_="unique")
    op.drop_column("scrape_runs", "manifest_sha256")
    op.drop_column("scrape_runs", "scope")
    op.drop_column("scrape_runs", "kind")
