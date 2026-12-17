"""Google sign-in: users.google_sub, users.email_verified_at, and password_hash may be null.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("google_sub", sa.String(255)))
        batch.add_column(sa.Column("email_verified_at", sa.DateTime(timezone=True)))
        batch.alter_column("password_hash", existing_type=sa.String(255), nullable=True)
        batch.create_unique_constraint("uq_users_google_sub", ["google_sub"])


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("uq_users_google_sub", type_="unique")
        batch.alter_column("password_hash", existing_type=sa.String(255), nullable=False)
        batch.drop_column("email_verified_at")
        batch.drop_column("google_sub")
