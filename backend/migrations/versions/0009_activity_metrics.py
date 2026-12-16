"""Add daily_metrics and cardio_sessions tables.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "daily_metrics",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("steps", sa.Integer()),
        sa.Column("sleep_min", sa.Integer()),
        sa.Column("water_ml", sa.Integer()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_daily_metrics_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "day", name="pk_daily_metrics"),
    )
    op.create_table(
        "cardio_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("distance_km", sa.Float()),
        sa.Column("rpe", sa.Integer()),
        sa.Column("client_id", sa.String(36)),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_cardio_sessions_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "client_id", name="uq_cardio_sessions_user_client"),
    )
    op.create_index("ix_cardio_sessions_user_id", "cardio_sessions", ["user_id"])
    op.create_index("ix_cardio_sessions_day", "cardio_sessions", ["day"])


def downgrade() -> None:
    op.drop_index("ix_cardio_sessions_day", table_name="cardio_sessions")
    op.drop_index("ix_cardio_sessions_user_id", table_name="cardio_sessions")
    op.drop_table("cardio_sessions")
    op.drop_table("daily_metrics")
