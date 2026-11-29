"""indexed supply (SUP-1): seo_page_demand (Search Console) and supply_targets

Revision ID: 0034
Revises: 0033
Create Date: 2026-11-29 18:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=8)


def upgrade() -> None:
    op.create_table(
        "seo_page_demand",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source", _enum("demand_source", "api", "csv"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("period_days", sa.SmallInteger(), nullable=False),
        sa.Column("page_url", sa.String(length=600), nullable=False),
        sa.Column("page_path", sa.String(length=500), nullable=False),
        sa.Column("query", sa.String(length=300), nullable=False),
        sa.Column("clicks", sa.Integer(), nullable=False),
        sa.Column("impressions", sa.Integer(), nullable=False),
        sa.Column("ctr", sa.Float(), nullable=False),
        sa.Column("position", sa.Float(), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source", "day", "page_url", "query", name="uq_seo_page_demand_row"),
    )
    op.create_index("ix_seo_page_demand_path_day", "seo_page_demand", ["page_path", "day"])
    op.create_index("ix_seo_page_demand_day", "seo_page_demand", ["day"])
    op.create_table(
        "supply_targets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("street_id", sa.Uuid(), nullable=False),
        sa.Column(
            "transaction", _enum("target_transaction", "sale", "rent", "both"), nullable=False
        ),
        sa.Column("impressions_28d", sa.Integer(), nullable=False),
        sa.Column("clicks_28d", sa.Integer(), nullable=False),
        sa.Column("avg_position", sa.Float(), nullable=True),
        sa.Column("client_live", sa.Integer(), nullable=False),
        sa.Column("indexed_live", sa.Integer(), nullable=False),
        sa.Column("priority", sa.Float(), nullable=False),
        sa.Column("priority_components", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", _enum("target_status", "active", "manual", "paused"), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("status_changed_by_staff_id", sa.Uuid(), nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["street_id"], ["market_streets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["status_changed_by_staff_id"], ["staff_users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "street_id", "transaction", name="uq_supply_targets_street_transaction"
        ),
    )
    op.create_index("ix_supply_targets_street_id", "supply_targets", ["street_id"])


def downgrade() -> None:
    op.drop_index("ix_supply_targets_street_id", table_name="supply_targets")
    op.drop_table("supply_targets")
    op.drop_index("ix_seo_page_demand_day", table_name="seo_page_demand")
    op.drop_index("ix_seo_page_demand_path_day", table_name="seo_page_demand")
    op.drop_table("seo_page_demand")
