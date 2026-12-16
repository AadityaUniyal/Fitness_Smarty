"""Add exercise_feedback table for the Thompson-sampling exercise recommender.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "exercise_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("exercise_key", sa.String(40), nullable=False),
        sa.Column("slot", sa.String(40), nullable=False),
        sa.Column("rated_on", sa.Date(), nullable=False),
        sa.Column("rating", sa.String(12), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_exercise_feedback_user_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("user_id", "exercise_key", "rated_on", name="uq_exercise_feedback_user_ex_day"),
    )
    op.create_index("ix_exercise_feedback_user_id", "exercise_feedback", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_exercise_feedback_user_id", table_name="exercise_feedback")
    op.drop_table("exercise_feedback")
