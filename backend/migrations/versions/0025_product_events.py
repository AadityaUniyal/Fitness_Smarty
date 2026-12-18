"""product_events (one row per user and funnel event, holding only the date) and users.last_seen_on.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "product_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event", sa.String(20), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        # Also the index for lookups and cascading deletes by user: user_id is its first column.
        sa.UniqueConstraint("user_id", "event", name="uq_product_events_user_event"),
    )
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("last_seen_on", sa.Date(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("last_seen_on")
    op.drop_table("product_events")
