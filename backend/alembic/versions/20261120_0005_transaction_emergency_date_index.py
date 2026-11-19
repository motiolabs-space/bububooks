"""transaction emergency and date index

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-20 09:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Mood engine: the Darurat spending before a month and the Darurat rows of a month
    # were found by walking every spending row of the history.
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        batch_op.create_index(
            "ix_transactions_is_emergency_date", ["is_emergency", "date"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("transactions", schema=None) as batch_op:
        batch_op.drop_index("ix_transactions_is_emergency_date")
