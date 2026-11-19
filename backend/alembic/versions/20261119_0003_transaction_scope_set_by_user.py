"""transaction scope set by user

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-19 14:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        # The server default fills the rows that already exist: no scope was locked yet.
        batch_op.add_column(
            sa.Column("scope_set_by_user", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        batch_op.drop_column("scope_set_by_user")
