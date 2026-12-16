"""Trainer: training profiles and logged sets.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "training_profiles",
        sa.Column("user_id", sa.Integer(), primary_key=True),
        sa.Column("goal", sa.String(10), nullable=False),
        sa.Column("experience", sa.String(12), nullable=False),
        sa.Column("days_per_week", sa.Integer(), nullable=False),
        sa.Column("session_minutes", sa.Integer(), nullable=False),
        sa.Column("equipment", sa.String(10), nullable=False),
        sa.Column("avoid", sa.JSON(), nullable=False),
        sa.Column("swaps", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_training_profiles_user_id_users", ondelete="CASCADE"
        ),
    )
    op.create_table(
        "workout_sets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("exercise_key", sa.String(40), nullable=False),
        sa.Column("set_index", sa.Integer(), nullable=False),
        sa.Column("weight_kg", sa.Float()),
        sa.Column("reps", sa.Integer(), nullable=False),
        sa.Column("rir", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_workout_sets_user_id_users", ondelete="CASCADE"),
    )
    op.create_index("ix_workout_sets_user_id", "workout_sets", ["user_id"])
    op.create_index("ix_workout_sets_performed_on", "workout_sets", ["performed_on"])


def downgrade() -> None:
    op.drop_index("ix_workout_sets_performed_on", table_name="workout_sets")
    op.drop_index("ix_workout_sets_user_id", table_name="workout_sets")
    op.drop_table("workout_sets")
    op.drop_table("training_profiles")
