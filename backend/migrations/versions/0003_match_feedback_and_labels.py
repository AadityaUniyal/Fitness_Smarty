"""Real matching data: corrections captured while logging, and blind labels for a held-out test set.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "match_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("entry_id", sa.Integer()),
        sa.Column("said", sa.String(200), nullable=False),
        sa.Column("suggested_code", sa.String(20)),
        sa.Column("candidates", sa.JSON(), nullable=False),
        sa.Column("chosen_code", sa.String(20)),
        sa.Column("parsed_grams", sa.Float(), nullable=False),
        sa.Column("final_grams", sa.Float(), nullable=False),
        sa.Column("scorer", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_match_feedback_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["entry_id"], ["log_entries.id"], name="fk_match_feedback_entry_id_log_entries", ondelete="SET NULL"
        ),
    )
    op.create_index("ix_match_feedback_user_id", "match_feedback", ["user_id"])

    op.create_table(
        "labelled_meals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("labeller_id", sa.Integer(), nullable=False),
        sa.Column("author", sa.String(40), nullable=False),
        sa.Column("text", sa.String(500), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("items", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("labelled_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["labeller_id"], ["users.id"], name="fk_labelled_meals_labeller_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("labeller_id", "author", "text", name="uq_labelled_meals_labeller_id"),
    )
    op.create_index("ix_labelled_meals_labeller_id", "labelled_meals", ["labeller_id"])


def downgrade() -> None:
    op.drop_index("ix_labelled_meals_labeller_id", table_name="labelled_meals")
    op.drop_table("labelled_meals")
    op.drop_index("ix_match_feedback_user_id", table_name="match_feedback")
    op.drop_table("match_feedback")
