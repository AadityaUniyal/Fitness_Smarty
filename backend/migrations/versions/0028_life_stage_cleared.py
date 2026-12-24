"""users.life_stage_cleared_on: after birth, the day exercise was cleared (app/her/life_stage.py).

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("life_stage_cleared_on", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "life_stage_cleared_on")
