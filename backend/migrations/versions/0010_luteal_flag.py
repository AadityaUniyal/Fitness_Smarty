"""Add opt-in coarse weekly luteal flag columns to users.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("share_luteal_flag", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("late_luteal_week", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "late_luteal_week")
    op.drop_column("users", "share_luteal_flag")
