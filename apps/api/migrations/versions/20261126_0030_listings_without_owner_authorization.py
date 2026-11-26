"""owner authorization no longer required: listings waiting for the staff check go live

The old rule 2 (owner authorization before publishing) was removed. Listings in `pending_review`
were waiting only for staff to check that authorization, so they become `published` now.
`owner_authorizations` is kept as dormant data; nothing reads it.

Revision ID: 0030
Revises: 0029
Create Date: 2026-11-26 12:00:00+00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE listings
           SET status = 'published',
               published_at = COALESCE(published_at, now()),
               unpublished_at = NULL,
               unpublish_reason = NULL
         WHERE status = 'pending_review'
        """
    )


def downgrade() -> None:
    # Which listings were waiting is not recorded; they stay published.
    pass
