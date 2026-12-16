"""Sakhi life stage: pregnant (with due date) or breastfeeding (with the baby's birth date).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("life_stage", sa.String(15)))
        batch.add_column(sa.Column("life_stage_date", sa.Date()))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("life_stage_date")
        batch.drop_column("life_stage")
