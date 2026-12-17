"""Add training_profiles.split and .weekdays: the split style the user chose, and their training weekdays.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("training_profiles") as batch:
        batch.add_column(sa.Column("split", sa.String(length=12), nullable=False, server_default="auto"))
        batch.add_column(sa.Column("weekdays", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("training_profiles") as batch:
        batch.drop_column("weekdays")
        batch.drop_column("split")
