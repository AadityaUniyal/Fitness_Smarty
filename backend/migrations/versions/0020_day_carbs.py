"""Training-day carbohydrate: training_profiles.day_carbs.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("training_profiles") as batch:
        batch.add_column(sa.Column("day_carbs", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    with op.batch_alter_table("training_profiles") as batch:
        batch.drop_column("day_carbs")
