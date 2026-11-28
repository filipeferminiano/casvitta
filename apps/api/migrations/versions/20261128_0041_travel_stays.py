"""travel hosts, stays, rates, calendar blocks and booking requests

Tenant tables (workspace_id): a host belongs to one account. Stays are read cross-tenant only
through app/domains/travel/stays.py (published, verified hosts).

Revision ID: 0041
Revises: 0040
Create Date: 2026-11-28 23:15:08.700792+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "hosts",
        sa.Column(
            "kind",
            sa.Enum(
                "owner",
                "inn_hotel",
                "manager",
                "broker",
                name="host_kind",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("whatsapp_e164", sa.String(length=20), nullable=True),
        sa.Column(
            "identity_status",
            sa.Enum(
                "pending",
                "in_review",
                "valid",
                "invalid",
                "not_informed",
                name="host_identity_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column(
            "ownership_status",
            sa.Enum(
                "pending",
                "in_review",
                "valid",
                "invalid",
                "not_informed",
                name="host_ownership_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("cnpj", sa.String(length=14), nullable=True),
        sa.Column(
            "cnpj_status",
            sa.Enum(
                "pending",
                "in_review",
                "valid",
                "invalid",
                "not_informed",
                name="host_cnpj_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("cadastur_number", sa.String(length=40), nullable=True),
        sa.Column("cadastur_expires_on", sa.Date(), nullable=True),
        sa.Column(
            "cadastur_status",
            sa.Enum(
                "pending",
                "in_review",
                "valid",
                "invalid",
                "not_informed",
                name="host_cadastur_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("broker_profile_id", sa.Uuid(), nullable=True),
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
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["broker_profile_id"],
            ["broker_profiles.id"],
            name=op.f("fk_hosts_broker_profile_id_broker_profiles"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_hosts_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hosts")),
        sa.UniqueConstraint("workspace_id", name="uq_hosts_workspace"),
    )
    op.create_index(op.f("ix_hosts_workspace_id"), "hosts", ["workspace_id"], unique=False)
    op.create_table(
        "stays",
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("host_id", sa.Uuid(), nullable=False),
        sa.Column("property_id", sa.Uuid(), nullable=True),
        sa.Column("destination_id", sa.Uuid(), nullable=False),
        sa.Column("region_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "draft",
                "published",
                "paused",
                name="stay_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "kind",
            sa.Enum(
                "house",
                "chalet",
                "apartment",
                "studio",
                "room",
                name="stay_kind",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("capacity", sa.SmallInteger(), nullable=False),
        sa.Column("bedrooms", sa.SmallInteger(), nullable=False),
        sa.Column("bathrooms", sa.SmallInteger(), nullable=False),
        sa.Column("parking", sa.SmallInteger(), nullable=False),
        sa.Column("beach_distance_m", sa.Integer(), nullable=True),
        sa.Column(
            "amenities",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("checkin_time", sa.Time(), nullable=False),
        sa.Column("checkout_time", sa.Time(), nullable=False),
        sa.Column("max_pets", sa.SmallInteger(), nullable=False),
        sa.Column("parties_allowed", sa.Boolean(), nullable=False),
        sa.Column("quiet_from", sa.Time(), nullable=True),
        sa.Column("quiet_to", sa.Time(), nullable=True),
        sa.Column("cleaning_fee_cents", sa.Integer(), nullable=True),
        sa.Column("deposit_cents", sa.Integer(), nullable=True),
        sa.Column("deposit_return_days", sa.SmallInteger(), nullable=True),
        sa.Column("tourism_tax_cents", sa.Integer(), nullable=True),
        sa.Column(
            "cancellation_policy",
            sa.Enum(
                "flexible",
                "moderate",
                "strict",
                name="cancellation_policy",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=True,
        ),
        sa.Column(
            "booking_mode",
            sa.Enum(
                "whatsapp_request",
                "protected",
                name="booking_mode",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column(
            "condo_statement",
            sa.Enum(
                "allows",
                "forbids",
                "not_applicable",
                "not_informed",
                name="condo_statement",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("condo_statement_on", sa.Date(), nullable=True),
        sa.Column("latitude", sa.Numeric(precision=9, scale=6), nullable=True),
        sa.Column("longitude", sa.Numeric(precision=9, scale=6), nullable=True),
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
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["destination_id"],
            ["destinations.id"],
            name=op.f("fk_stays_destination_id_destinations"),
        ),
        sa.ForeignKeyConstraint(
            ["host_id"], ["hosts.id"], name=op.f("fk_stays_host_id_hosts"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["property_id"],
            ["properties.id"],
            name=op.f("fk_stays_property_id_properties"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["region_id"],
            ["destination_regions.id"],
            name=op.f("fk_stays_region_id_destination_regions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_stays_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stays")),
        sa.UniqueConstraint("code", name="uq_stays_code"),
    )
    op.create_index(
        "ix_stays_destination_status", "stays", ["destination_id", "status"], unique=False
    )
    op.create_index(op.f("ix_stays_workspace_id"), "stays", ["workspace_id"], unique=False)
    op.create_table(
        "stay_rate_periods",
        sa.Column("stay_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "base",
                "weekdays",
                "season",
                "package",
                name="rate_kind",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("starts_on", sa.Date(), nullable=True),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column(
            "weekdays",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("nightly_cents", sa.Integer(), nullable=True),
        sa.Column("package_cents", sa.Integer(), nullable=True),
        sa.Column("min_nights", sa.SmallInteger(), nullable=False),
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
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["stay_id"],
            ["stays.id"],
            name=op.f("fk_stay_rate_periods_stay_id_stays"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_stay_rate_periods_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stay_rate_periods")),
    )
    op.create_index(
        op.f("ix_stay_rate_periods_stay_id"), "stay_rate_periods", ["stay_id"], unique=False
    )
    op.create_index(
        op.f("ix_stay_rate_periods_workspace_id"),
        "stay_rate_periods",
        ["workspace_id"],
        unique=False,
    )
    op.create_table(
        "booking_requests",
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("stay_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("lead_id", sa.Uuid(), nullable=True),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("checkin", sa.Date(), nullable=False),
        sa.Column("checkout", sa.Date(), nullable=False),
        sa.Column("adults", sa.SmallInteger(), nullable=False),
        sa.Column("children", sa.SmallInteger(), nullable=False),
        sa.Column("total_cents", sa.Integer(), nullable=False),
        sa.Column("deposit_cents", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "new",
                "contract_sent",
                "deposit_registered",
                "declined",
                "conflict",
                "expired",
                name="request_status",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column("origin", sa.String(length=200), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_booking_requests_conversation_id_conversations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["lead_id"],
            ["leads.id"],
            name=op.f("fk_booking_requests_lead_id_leads"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["person_id"],
            ["people.id"],
            name=op.f("fk_booking_requests_person_id_people"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["stay_id"],
            ["stays.id"],
            name=op.f("fk_booking_requests_stay_id_stays"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_booking_requests_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_booking_requests")),
        sa.UniqueConstraint("code", name="uq_booking_requests_code"),
    )
    op.create_index(
        op.f("ix_booking_requests_stay_id"), "booking_requests", ["stay_id"], unique=False
    )
    op.create_index(
        op.f("ix_booking_requests_workspace_id"), "booking_requests", ["workspace_id"], unique=False
    )
    op.create_table(
        "stay_calendar_blocks",
        sa.Column("stay_id", sa.Uuid(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                "casvitta",
                "ical",
                "owner",
                name="block_source",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("platform", sa.String(length=40), nullable=True),
        sa.Column("external_uid", sa.String(length=255), nullable=True),
        sa.Column("hold_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("booking_request_id", sa.Uuid(), nullable=True),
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
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["booking_request_id"],
            ["booking_requests.id"],
            name=op.f("fk_stay_calendar_blocks_booking_request_id_booking_requests"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["stay_id"],
            ["stays.id"],
            name=op.f("fk_stay_calendar_blocks_stay_id_stays"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_stay_calendar_blocks_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stay_calendar_blocks")),
    )
    op.create_index(
        "ix_stay_calendar_blocks_stay_dates",
        "stay_calendar_blocks",
        ["stay_id", "starts_on"],
        unique=False,
    )
    op.create_index(
        op.f("ix_stay_calendar_blocks_workspace_id"),
        "stay_calendar_blocks",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_stay_calendar_blocks_workspace_id"), table_name="stay_calendar_blocks")
    op.drop_index("ix_stay_calendar_blocks_stay_dates", table_name="stay_calendar_blocks")
    op.drop_table("stay_calendar_blocks")
    op.drop_index(op.f("ix_booking_requests_workspace_id"), table_name="booking_requests")
    op.drop_index(op.f("ix_booking_requests_stay_id"), table_name="booking_requests")
    op.drop_table("booking_requests")
    op.drop_index(op.f("ix_stay_rate_periods_workspace_id"), table_name="stay_rate_periods")
    op.drop_index(op.f("ix_stay_rate_periods_stay_id"), table_name="stay_rate_periods")
    op.drop_table("stay_rate_periods")
    op.drop_index(op.f("ix_stays_workspace_id"), table_name="stays")
    op.drop_index("ix_stays_destination_status", table_name="stays")
    op.drop_table("stays")
    op.drop_index(op.f("ix_hosts_workspace_id"), table_name="hosts")
    op.drop_table("hosts")
