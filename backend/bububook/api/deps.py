"""Dependencies shared by the routers."""

import datetime as dt
from typing import Annotated

from fastapi import Depends, Path, Query
from sqlalchemy.orm import Session

from bububook.core.db import get_session
from bububook.services.strategy_changes import apply_due


def get_today() -> dt.date:
    """The current day on this machine. Tests replace it to pin the date."""
    return dt.date.today()


SessionDep = Annotated[Session, Depends(get_session)]
TodayDep = Annotated[dt.date, Depends(get_today)]


def apply_due_strategy(session: SessionDep, today: TodayDep) -> None:
    """A strategy change scheduled for a month that has come becomes the active version.

    Runs before every API request, so "active" always means "in force today", also when
    the app stays open across the first day of a month. One indexed lookup when nothing
    is scheduled.
    """
    apply_due(session, today)


# Ids are 32-bit integers on PostgreSQL; a larger number can never match a row.
PathId = Annotated[int, Path(ge=1, le=2_147_483_647)]
MonthQuery = Annotated[str, Query(min_length=7, max_length=7, description="YYYY-MM")]
