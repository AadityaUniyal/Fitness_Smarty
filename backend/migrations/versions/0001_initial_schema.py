"""Initial v2 schema: users, foods, log entries, weigh-ins, weekly targets.

Revision ID: 0001
Revises:
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sex", sa.String(10)),
        sa.Column("birth_year", sa.Integer()),
        sa.Column("height_cm", sa.Float()),
        sa.Column("activity", sa.String(20)),
        sa.Column("goal_kind", sa.String(10)),
        sa.Column("goal_rate_kg_per_week", sa.Float()),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "foods",
        sa.Column("code", sa.String(20), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("kcal_100g", sa.Float(), nullable=False),
        sa.Column("protein_100g", sa.Float(), nullable=False),
        sa.Column("carbs_100g", sa.Float(), nullable=False),
        sa.Column("fat_100g", sa.Float(), nullable=False),
        sa.Column("fibre_100g", sa.Float(), nullable=False),
        sa.Column("serving_unit", sa.String(50)),
        sa.Column("serving_g", sa.Float()),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("quality_flags", sa.JSON(), nullable=False),
    )

    op.create_table(
        "log_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("eaten_on", sa.Date(), nullable=False),
        sa.Column("meal", sa.String(10), nullable=False),
        sa.Column("food_code", sa.String(20)),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("portion_text", sa.String(100), nullable=False),
        sa.Column("grams", sa.Float(), nullable=False),
        sa.Column("kcal", sa.Float(), nullable=False),
        sa.Column("protein_g", sa.Float(), nullable=False),
        sa.Column("carbs_g", sa.Float(), nullable=False),
        sa.Column("fat_g", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_log_entries_user_id_users", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["food_code"], ["foods.code"], name="fk_log_entries_food_code_foods"),
    )
    op.create_index("ix_log_entries_user_id", "log_entries", ["user_id"])
    op.create_index("ix_log_entries_eaten_on", "log_entries", ["eaten_on"])

    op.create_table(
        "weight_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("measured_on", sa.Date(), nullable=False),
        sa.Column("weight_kg", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_weight_entries_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "measured_on", name="uq_weight_entries_user_id"),
    )
    op.create_index("ix_weight_entries_user_id", "weight_entries", ["user_id"])

    op.create_table(
        "weekly_targets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("calories", sa.Integer(), nullable=False),
        sa.Column("protein_g", sa.Integer(), nullable=False),
        sa.Column("carbs_g", sa.Integer(), nullable=False),
        sa.Column("fat_g", sa.Integer(), nullable=False),
        sa.Column("tdee", sa.Float(), nullable=False),
        sa.Column("tdee_sd", sa.Float(), nullable=False),
        sa.Column("confidence", sa.String(10), nullable=False),
        sa.Column("explanation", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_weekly_targets_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "week_start", name="uq_weekly_targets_user_id"),
    )
    op.create_index("ix_weekly_targets_user_id", "weekly_targets", ["user_id"])


def downgrade() -> None:
    for table in ("weekly_targets", "weight_entries", "log_entries", "foods", "users"):
        op.drop_table(table)
