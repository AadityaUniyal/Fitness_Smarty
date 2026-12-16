"""Add composite index and unique set-index constraint to workout_sets.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_workout_sets_user_exercise_day",
        "workout_sets",
        ["user_id", "exercise_key", "performed_on"],
    )
    with op.batch_alter_table("workout_sets") as batch_op:
        batch_op.create_unique_constraint(
            "uq_workout_sets_user_ex_day_idx",
            ["user_id", "exercise_key", "performed_on", "set_index"],
        )


def downgrade() -> None:
    with op.batch_alter_table("workout_sets") as batch_op:
        batch_op.drop_constraint("uq_workout_sets_user_ex_day_idx", type_="unique")
    op.drop_index("ix_workout_sets_user_exercise_day", table_name="workout_sets")
