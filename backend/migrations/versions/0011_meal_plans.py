"""Add meal_plans: one stored day plan per user and day, for measuring adherence.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "meal_plans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("veg", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("targets", sa.JSON(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_meal_plans_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "day", name="uq_meal_plans_user_day"),
    )
    op.create_index("ix_meal_plans_user_id", "meal_plans", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_meal_plans_user_id", table_name="meal_plans")
    op.drop_table("meal_plans")
