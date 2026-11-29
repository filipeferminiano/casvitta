"""travel host documents, ical feeds and request reasons

Revision ID: 0042
Revises: 0041
Create Date: 2026-11-29 20:22:39.258345+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "host_documents",
        sa.Column("host_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "identity",
                "ownership",
                "cnpj_card",
                "cadastur",
                "operating_license",
                "management_contract",
                name="host_document_kind",
                native_enum=False,
                create_constraint=True,
                length=24,
            ),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(length=300), nullable=False),
        sa.Column("filename", sa.String(length=200), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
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
            ["host_id"],
            ["hosts.id"],
            name=op.f("fk_host_documents_host_id_hosts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_host_documents_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_host_documents")),
    )
    op.create_index(op.f("ix_host_documents_host_id"), "host_documents", ["host_id"], unique=False)
    op.create_index(
        op.f("ix_host_documents_workspace_id"), "host_documents", ["workspace_id"], unique=False
    )
    op.create_table(
        "ical_feeds",
        sa.Column("stay_id", sa.Uuid(), nullable=False),
        sa.Column(
            "platform",
            sa.Enum(
                "airbnb",
                "booking",
                "other",
                name="ical_platform",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "ok",
                "error",
                name="ical_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.String(length=200), nullable=True),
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
            ["stay_id"], ["stays.id"], name=op.f("fk_ical_feeds_stay_id_stays"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name=op.f("fk_ical_feeds_workspace_id_workspaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ical_feeds")),
        sa.UniqueConstraint("stay_id", "url", name="uq_ical_feeds_stay_url"),
    )
    op.create_index(op.f("ix_ical_feeds_stay_id"), "ical_feeds", ["stay_id"], unique=False)
    op.create_index(
        op.f("ix_ical_feeds_workspace_id"), "ical_feeds", ["workspace_id"], unique=False
    )
    op.add_column(
        "booking_requests", sa.Column("status_reason", sa.String(length=300), nullable=True)
    )
    op.add_column("hosts", sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("hosts", sa.Column("review_reason", sa.String(length=500), nullable=True))
    op.add_column("stay_calendar_blocks", sa.Column("ical_feed_id", sa.Uuid(), nullable=True))
    op.create_index(
        op.f("ix_stay_calendar_blocks_ical_feed_id"),
        "stay_calendar_blocks",
        ["ical_feed_id"],
        unique=False,
    )
    op.create_foreign_key(
        op.f("fk_stay_calendar_blocks_ical_feed_id_ical_feeds"),
        "stay_calendar_blocks",
        "ical_feeds",
        ["ical_feed_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.add_column("stays", sa.Column("ical_token", sa.String(length=40), nullable=True))
    op.create_unique_constraint(op.f("uq_stays_ical_token"), "stays", ["ical_token"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_stays_ical_token"), "stays", type_="unique")
    op.drop_column("stays", "ical_token")
    op.drop_constraint(
        op.f("fk_stay_calendar_blocks_ical_feed_id_ical_feeds"),
        "stay_calendar_blocks",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_stay_calendar_blocks_ical_feed_id"), table_name="stay_calendar_blocks")
    op.drop_column("stay_calendar_blocks", "ical_feed_id")
    op.drop_column("hosts", "review_reason")
    op.drop_column("hosts", "submitted_at")
    op.drop_column("booking_requests", "status_reason")
    op.drop_index(op.f("ix_ical_feeds_workspace_id"), table_name="ical_feeds")
    op.drop_index(op.f("ix_ical_feeds_stay_id"), table_name="ical_feeds")
    op.drop_table("ical_feeds")
    op.drop_index(op.f("ix_host_documents_workspace_id"), table_name="host_documents")
    op.drop_index(op.f("ix_host_documents_host_id"), table_name="host_documents")
    op.drop_table("host_documents")
