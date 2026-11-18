"""import pipeline columns

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-19 05:45:33.370077
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("import_files", schema=None) as batch_op:
        # Server defaults fill the rows that already exist; new rows get the model defaults.
        batch_op.add_column(
            sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(sa.Column("account_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("stored_name", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("mapping", sa.JSON(), nullable=True))
        batch_op.add_column(
            sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.create_index(
            batch_op.f("ix_import_files_account_id"), ["account_id"], unique=False
        )
        batch_op.create_foreign_key(
            batch_op.f("fk_import_files_account_id_accounts"), "accounts", ["account_id"], ["id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("import_files", schema=None) as batch_op:
        batch_op.drop_constraint(
            batch_op.f("fk_import_files_account_id_accounts"), type_="foreignkey"
        )
        batch_op.drop_index(batch_op.f("ix_import_files_account_id"))
        batch_op.drop_column("needs_review")
        batch_op.drop_column("mapping")
        batch_op.drop_column("stored_name")
        batch_op.drop_column("account_id")
        batch_op.drop_column("duplicate_count")
