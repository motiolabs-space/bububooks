"""percent and meter range checks

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-20 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERCENT_RANGE = "percent >= 0 AND percent <= 10000"
KENYANG_RANGE = "kenyang >= 0 AND kenyang <= 100"
DISIPLIN_RANGE = "disiplin >= 0 AND disiplin <= 100"


def _clamp(table: str, column: str, highest: int) -> None:
    """Bring a value outside the range to its nearest end.

    The services never write such a value, so this changes nothing on a healthy
    database. It is here so that one odd row cannot stop the app from starting.
    """
    target = sa.table(table, sa.column(column, sa.Integer))
    value = target.c[column]
    op.execute(target.update().where(value < 0).values({column: 0}))
    op.execute(target.update().where(value > highest).values({column: highest}))


def upgrade() -> None:
    # The services check these ranges; the database now refuses them too, whatever
    # code writes the row. The total of a strategy (100%) stays a rule of the service.
    _clamp("funds", "percent", 10000)
    _clamp("mood_snapshots", "kenyang", 100)
    _clamp("mood_snapshots", "disiplin", 100)
    with op.batch_alter_table("funds", schema=None) as batch_op:
        batch_op.create_check_constraint(op.f("ck_funds_percent_range"), PERCENT_RANGE)
    with op.batch_alter_table("mood_snapshots", schema=None) as batch_op:
        batch_op.create_check_constraint(op.f("ck_mood_snapshots_kenyang_range"), KENYANG_RANGE)
        batch_op.create_check_constraint(op.f("ck_mood_snapshots_disiplin_range"), DISIPLIN_RANGE)


def downgrade() -> None:
    with op.batch_alter_table("mood_snapshots", schema=None) as batch_op:
        batch_op.drop_constraint(op.f("ck_mood_snapshots_disiplin_range"), type_="check")
        batch_op.drop_constraint(op.f("ck_mood_snapshots_kenyang_range"), type_="check")
    with op.batch_alter_table("funds", schema=None) as batch_op:
        batch_op.drop_constraint(op.f("ck_funds_percent_range"), type_="check")
