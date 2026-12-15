"""Idempotent meal logging (log_batches) and drop the unused foods table.

The food catalog is read-only reference data held in memory, so the foods table was never filled;
the foreign key from log_entries.food_code to it goes too.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Databases created by create_all before migrations existed have an unnamed food_code foreign key;
# this naming convention lets batch mode find it on SQLite.
LEGACY_NAMING = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}


def upgrade() -> None:
    op.create_table(
        "log_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_log_batches_user_id_users", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "client_id", name="uq_log_batches_user_id"),
    )
    op.create_index("ix_log_batches_user_id", "log_batches", ["user_id"])

    with op.batch_alter_table("log_entries", naming_convention=LEGACY_NAMING) as batch:
        batch.drop_constraint("fk_log_entries_food_code_foods", type_="foreignkey")
        batch.add_column(sa.Column("batch_id", sa.Integer()))
        batch.create_foreign_key(
            "fk_log_entries_batch_id_log_batches", "log_batches", ["batch_id"], ["id"], ondelete="CASCADE"
        )
        batch.create_index("ix_log_entries_batch_id", ["batch_id"])

    op.drop_table("foods")


def downgrade() -> None:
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
    with op.batch_alter_table("log_entries") as batch:
        batch.drop_index("ix_log_entries_batch_id")
        batch.drop_constraint("fk_log_entries_batch_id_log_batches", type_="foreignkey")
        batch.drop_column("batch_id")
        batch.create_foreign_key("fk_log_entries_food_code_foods", "foods", ["food_code"], ["code"])
    op.drop_table("log_batches")
