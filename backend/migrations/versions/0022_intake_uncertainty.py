"""Log entries remember how the food was picked (for intake uncertainty) and when they were last edited.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("log_entries", sa.Column("source", sa.String(8), nullable=True))
    op.add_column("log_entries", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("log_entries", "updated_at")
    op.drop_column("log_entries", "source")
