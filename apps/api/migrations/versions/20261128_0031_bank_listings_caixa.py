"""bank listings: properties banks sell themselves (Caixa), daily list snapshots and change events

Platform-level tables (no workspace). See docs/research/CAIXA_DATA_EVALUATION.md.

Revision ID: 0031
Revises: 0030
Create Date: 2026-11-28 12:30:50.704306+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "bank_list_snapshots",
        sa.Column(
            "source",
            sa.Enum(
                "caixa", name="bank_source", native_enum=False, create_constraint=True, length=16
            ),
            nullable=False,
        ),
        sa.Column("snapshot_on", sa.Date(), nullable=False),
        sa.Column("generated_on", sa.Date(), nullable=True),
        sa.Column("last_modified", sa.String(length=40), nullable=True),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("applied", sa.Boolean(), nullable=False),
        sa.Column(
            "report",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bank_list_snapshots")),
    )
    op.create_index(
        "ix_bank_list_snapshots_source_day",
        "bank_list_snapshots",
        ["source", "snapshot_on"],
        unique=False,
    )
    op.create_table(
        "bank_listings",
        sa.Column(
            "source",
            sa.Enum(
                "caixa", name="bank_source", native_enum=False, create_constraint=True, length=16
            ),
            nullable=False,
        ),
        sa.Column("external_id", sa.String(length=20), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "active",
                "delisted",
                name="bank_listing_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column(
            "modality",
            sa.Enum(
                "direct_online",
                "online",
                "open_bid",
                "auction_sfi",
                "other",
                name="sale_modality",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column("modality_raw", sa.String(length=60), nullable=False),
        sa.Column(
            "property_type",
            sa.Enum(
                "apartment",
                "house",
                "land",
                "commercial",
                "rural",
                "other",
                name="bank_property_type",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("property_type_raw", sa.String(length=60), nullable=False),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("city_name", sa.String(length=80), nullable=False),
        sa.Column("city_slug", sa.String(length=80), nullable=False),
        sa.Column("neighborhood_raw", sa.String(length=120), nullable=True),
        sa.Column("address_raw", sa.String(length=300), nullable=False),
        sa.Column("street_number", sa.Integer(), nullable=True),
        sa.Column("cep", sa.String(length=8), nullable=True),
        sa.Column("city_id", sa.Uuid(), nullable=True),
        sa.Column("neighborhood_id", sa.Uuid(), nullable=True),
        sa.Column("street_id", sa.Uuid(), nullable=True),
        sa.Column("building_id", sa.Uuid(), nullable=True),
        sa.Column(
            "match_level",
            sa.Enum(
                "building",
                "neighborhood_street",
                "street_unique",
                "neighborhood",
                "unmatched",
                "not_covered",
                name="match_level",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=True,
        ),
        sa.Column("list_price_cents", sa.BigInteger(), nullable=False),
        sa.Column("appraisal_cents", sa.BigInteger(), nullable=False),
        sa.Column("min_price_1st_cents", sa.BigInteger(), nullable=True),
        sa.Column("min_price_2nd_cents", sa.BigInteger(), nullable=True),
        sa.Column("compared_price_cents", sa.BigInteger(), nullable=True),
        sa.Column("area_total_m2", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("area_private_m2", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("area_land_m2", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("area_suspect", sa.Boolean(), nullable=False),
        sa.Column("bedrooms", sa.SmallInteger(), nullable=True),
        sa.Column("parking", sa.SmallInteger(), nullable=True),
        sa.Column("financing_accepted", sa.Boolean(), nullable=True),
        sa.Column("accepts_fgts", sa.Boolean(), nullable=True),
        sa.Column("cash_only", sa.Boolean(), nullable=True),
        sa.Column("condo_debt_rule", sa.Text(), nullable=True),
        sa.Column("tax_debt_rule", sa.Text(), nullable=True),
        sa.Column(
            "events",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("next_event_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("edital_url", sa.String(length=300), nullable=True),
        sa.Column("detail_url", sa.String(length=300), nullable=False),
        sa.Column("municipal_registration", sa.String(length=40), nullable=True),
        sa.Column("failed_auctions_registered", sa.Boolean(), nullable=True),
        sa.Column("photo_count", sa.SmallInteger(), nullable=True),
        sa.Column("detail_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimate_center_cents", sa.BigInteger(), nullable=True),
        sa.Column("estimate_low_cents", sa.BigInteger(), nullable=True),
        sa.Column("estimate_high_cents", sa.BigInteger(), nullable=True),
        sa.Column(
            "estimate_confidence",
            sa.Enum(
                "alta",
                "media",
                "baixa",
                name="estimate_confidence",
                native_enum=False,
                create_constraint=True,
                length=8,
            ),
            nullable=True,
        ),
        sa.Column("estimate_comparables", sa.Integer(), nullable=True),
        sa.Column("estimate_basis", sa.String(length=24), nullable=True),
        sa.Column("estimate_window_end", sa.Date(), nullable=True),
        sa.Column("first_seen_on", sa.Date(), nullable=False),
        sa.Column("last_seen_on", sa.Date(), nullable=False),
        sa.Column("delisted_on", sa.Date(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["building_id"],
            ["market_buildings.id"],
            name=op.f("fk_bank_listings_building_id_market_buildings"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["city_id"],
            ["market_cities.id"],
            name=op.f("fk_bank_listings_city_id_market_cities"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["neighborhood_id"],
            ["market_neighborhoods.id"],
            name=op.f("fk_bank_listings_neighborhood_id_market_neighborhoods"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["street_id"],
            ["market_streets.id"],
            name=op.f("fk_bank_listings_street_id_market_streets"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bank_listings")),
        sa.UniqueConstraint("source", "external_id", name="uq_bank_listings_source_external_id"),
    )
    op.create_index(
        op.f("ix_bank_listings_last_seen_on"), "bank_listings", ["last_seen_on"], unique=False
    )
    op.create_index(
        "ix_bank_listings_status_city",
        "bank_listings",
        ["status", "state", "city_slug"],
        unique=False,
    )
    op.create_index(
        "ix_bank_listings_status_neighborhood",
        "bank_listings",
        ["status", "neighborhood_id"],
        unique=False,
    )
    op.create_table(
        "bank_listing_events",
        sa.Column("listing_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "listed",
                "price_changed",
                "modality_changed",
                "delisted",
                "relisted",
                name="bank_listing_event_kind",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column(
            "payload",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["listing_id"],
            ["bank_listings.id"],
            name=op.f("fk_bank_listing_events_listing_id_bank_listings"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bank_listing_events")),
    )
    op.create_index(
        op.f("ix_bank_listing_events_listing_id"),
        "bank_listing_events",
        ["listing_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_bank_listing_events_listing_id"), table_name="bank_listing_events")
    op.drop_table("bank_listing_events")
    op.drop_index("ix_bank_listings_status_neighborhood", table_name="bank_listings")
    op.drop_index("ix_bank_listings_status_city", table_name="bank_listings")
    op.drop_index(op.f("ix_bank_listings_last_seen_on"), table_name="bank_listings")
    op.drop_table("bank_listings")
    op.drop_index("ix_bank_list_snapshots_source_day", table_name="bank_list_snapshots")
    op.drop_table("bank_list_snapshots")
