"""Goals, body measurements, weekly roadmap decisions and scheduled-job runs (Smarty v3).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "goals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("look", sa.String(12), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("start_weight", sa.Float(), nullable=False),
        sa.Column("start_body_fat", sa.Float(), nullable=True),
        sa.Column("body_type", sa.String(10), nullable=True),
        sa.Column("deadline", sa.Date(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_goals_user_id", "goals", ["user_id"])
    op.create_table(
        "body_measurements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("measured_on", sa.Date(), nullable=False),
        sa.Column("waist_cm", sa.Float(), nullable=False),
        sa.Column("neck_cm", sa.Float(), nullable=False),
        sa.Column("hip_cm", sa.Float(), nullable=True),
        sa.UniqueConstraint("user_id", "measured_on"),
    )
    op.create_index("ix_body_measurements_user_id", "body_measurements", ["user_id"])
    op.create_table(
        "plan_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goal_id", sa.Integer(), sa.ForeignKey("goals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("model_version", sa.String(20), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False),
        sa.Column("outputs", sa.JSON(), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "week_start"),
    )
    op.create_index("ix_plan_decisions_user_id", "plan_decisions", ["user_id"])
    op.create_index("ix_plan_decisions_goal_id", "plan_decisions", ["goal_id"])
    op.create_table(
        "job_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job", sa.String(40), nullable=False),
        sa.Column("period", sa.String(20), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("processed", sa.Integer(), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("job", "period"),
    )


def downgrade() -> None:
    op.drop_table("job_runs")
    op.drop_index("ix_plan_decisions_goal_id", "plan_decisions")
    op.drop_index("ix_plan_decisions_user_id", "plan_decisions")
    op.drop_table("plan_decisions")
    op.drop_index("ix_body_measurements_user_id", "body_measurements")
    op.drop_table("body_measurements")
    op.drop_index("ix_goals_user_id", "goals")
    op.drop_table("goals")
