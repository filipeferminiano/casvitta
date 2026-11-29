"""crawled data: scrape_runs (one per crawl and import), scrape_matches (staff review), and the
run on each enrichment record (CLAUDE.md §8.5)

Revision ID: 0032
Revises: 0031
Create Date: 2026-11-28 14:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=16)


def upgrade() -> None:
    op.create_table(
        "scrape_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("tool", sa.String(length=80), nullable=False),
        sa.Column("tool_version", sa.String(length=80), nullable=True),
        sa.Column("query", sa.String(length=500), nullable=True),
        sa.Column("area", sa.String(length=200), nullable=True),
        sa.Column("parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("operator", sa.String(length=80), nullable=False),
        sa.Column("kit_job_id", sa.String(length=64), nullable=True),
        sa.Column("file_name", sa.String(length=200), nullable=True),
        sa.Column("file_sha256", sa.String(length=64), nullable=True),
        sa.Column("legal_basis", sa.String(length=500), nullable=False),
        sa.Column(
            "status",
            _enum("scrape_run_status", "running", "ok", "degraded", "failed"),
            nullable=False,
        ),
        sa.Column("error", sa.String(length=300), nullable=True),
        sa.Column("rows_read", sa.Integer(), nullable=False),
        sa.Column("rows_created", sa.Integer(), nullable=False),
        sa.Column("rows_matched", sa.Integer(), nullable=False),
        sa.Column("rows_review", sa.Integer(), nullable=False),
        sa.Column("rows_skipped", sa.Integer(), nullable=False),
        sa.Column("outcomes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fill_rates", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("file_deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scrape_runs_source_started", "scrape_runs", ["source", "started_at"])
    op.create_table(
        "scrape_matches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("line", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("neighborhood", sa.String(length=120), nullable=True),
        sa.Column("place_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("candidate_prospect_id", sa.Uuid(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reason", sa.String(length=24), nullable=False),
        sa.Column(
            "decision", _enum("scrape_match_decision", "same", "different", "ignore"), nullable=True
        ),
        sa.Column("decided_by_staff_id", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("prospect_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["scrape_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["candidate_prospect_id"], ["prospects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["decided_by_staff_id"], ["staff_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["prospect_id"], ["prospects.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "line", name="uq_scrape_match_line"),
    )
    op.create_index("ix_scrape_matches_run_id", "scrape_matches", ["run_id"])
    op.create_index(
        "ix_scrape_matches_candidate_prospect_id", "scrape_matches", ["candidate_prospect_id"]
    )
    op.add_column("enrichment_records", sa.Column("scrape_run_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_enrichment_records_scrape_run_id_scrape_runs",
        "enrichment_records",
        "scrape_runs",
        ["scrape_run_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_enrichment_records_scrape_run_id", "enrichment_records", ["scrape_run_id"])


def downgrade() -> None:
    op.drop_index("ix_enrichment_records_scrape_run_id", table_name="enrichment_records")
    op.drop_constraint(
        "fk_enrichment_records_scrape_run_id_scrape_runs", "enrichment_records", type_="foreignkey"
    )
    op.drop_column("enrichment_records", "scrape_run_id")
    op.drop_index("ix_scrape_matches_candidate_prospect_id", table_name="scrape_matches")
    op.drop_index("ix_scrape_matches_run_id", table_name="scrape_matches")
    op.drop_table("scrape_matches")
    op.drop_index("ix_scrape_runs_source_started", table_name="scrape_runs")
    op.drop_table("scrape_runs")
