"""workout_set_versions: when each exercise-day's stored sets were recorded, so stale offline saves are refused.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workout_set_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("exercise_key", sa.String(40), nullable=False),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "exercise_key", "performed_on", name="uq_set_versions_user_ex_day"),
    )
    op.create_index("ix_workout_set_versions_user_id", "workout_set_versions", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_workout_set_versions_user_id", "workout_set_versions")
    op.drop_table("workout_set_versions")
