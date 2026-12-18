"""food_preferences (kept / swapped counts per planned food) and meal_plans.learned.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "food_preferences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("kept", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("swapped", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("user_id", "code", name="uq_food_preferences_user_code"),
    )
    op.create_index("ix_food_preferences_user_id", "food_preferences", ["user_id"])
    op.add_column("meal_plans", sa.Column("learned", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("meal_plans", "learned")
    op.drop_index("ix_food_preferences_user_id", "food_preferences")
    op.drop_table("food_preferences")
