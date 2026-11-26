"""prospects without a confirmed CRECI; Receita address and e-mail domain

Revision ID: 0029
Revises: 0028
Create Date: 2026-11-26 07:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("prospects", "creci_number", existing_type=sa.String(length=16), nullable=True)
    op.add_column("cnpj_companies", sa.Column("neighborhood", sa.String(length=120), nullable=True))
    op.add_column("cnpj_companies", sa.Column("postal_code", sa.String(length=8), nullable=True))
    op.add_column("cnpj_companies", sa.Column("email_domain", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("cnpj_companies", "email_domain")
    op.drop_column("cnpj_companies", "postal_code")
    op.drop_column("cnpj_companies", "neighborhood")
    op.execute("DELETE FROM prospects WHERE creci_number IS NULL")
    op.alter_column("prospects", "creci_number", existing_type=sa.String(length=16), nullable=False)
