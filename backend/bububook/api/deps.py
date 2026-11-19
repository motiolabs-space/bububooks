"""Dependencies shared by the routers."""

import datetime as dt
from typing import Annotated

from fastapi import Depends, Path, Query
from sqlalchemy.orm import Session

from bububook.core.db import get_session


def get_today() -> dt.date:
    """The current day on this machine. Tests replace it to pin the date."""
    return dt.date.today()


SessionDep = Annotated[Session, Depends(get_session)]
TodayDep = Annotated[dt.date, Depends(get_today)]
# Ids are 32-bit integers on PostgreSQL; a larger number can never match a row.
PathId = Annotated[int, Path(ge=1, le=2_147_483_647)]
MonthQuery = Annotated[str, Query(min_length=7, max_length=7, description="YYYY-MM")]
