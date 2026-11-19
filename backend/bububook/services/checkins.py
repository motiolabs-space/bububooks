"""The days with a record (PRD F6 rule 2, build spec 7.4).

One row per day in `daily_checkins`: `recorded` when the user recorded or imported
something that day, `no_transaction_today` when they said so. It is the day the user
did the recording that counts, never the date written on a transaction: importing an
old statement feeds Bubu today, and nothing can fill in days that have already passed.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bububook.models import DailyCheckin
from bububook.models.enums import CheckinKind


def _checkin_on(session: Session, day: date) -> DailyCheckin | None:
    return session.scalars(select(DailyCheckin).where(DailyCheckin.date == day)).first()


def _put_checkin(session: Session, day: date, kind: CheckinKind) -> DailyCheckin:
    """One row per day. `recorded` is never downgraded to `no_transaction_today`."""
    row = _checkin_on(session, day)
    if row is None:
        row = DailyCheckin(date=day, kind=kind)
        try:
            # A savepoint: another request may have written the same day just now, and
            # that must not undo the work this session is in the middle of.
            with session.begin_nested():
                session.add(row)
        except IntegrityError:
            row = session.scalars(select(DailyCheckin).where(DailyCheckin.date == day)).one()
    if kind == CheckinKind.RECORDED and row.kind != CheckinKind.RECORDED:
        row.kind = CheckinKind.RECORDED
    return row


def current_day() -> date:
    """This machine's date: the one place outside a request where the clock is read."""
    return date.today()


def mark_recorded(session: Session, today: date | None = None) -> None:
    """The user recorded or imported something today. The caller commits.

    `today` is None only for work with no request behind it (inbox watcher, CLI); the
    day then comes from `current_day`, which a test can replace.
    """
    _put_checkin(session, today or current_day(), CheckinKind.RECORDED)


def check_in(session: Session, today: date, kind: CheckinKind) -> DailyCheckin:
    """`Tidak ada transaksi hari ini`, or an explicit `recorded`. Always for today."""
    row = _put_checkin(session, today, kind)
    session.commit()
    return row


@dataclass(frozen=True, slots=True)
class RecordDays:
    last: date | None
    today_kind: CheckinKind | None
    streak: int


def record_days(session: Session, today: date) -> RecordDays:
    """Last day with a record and the streak of consecutive days.

    A streak that reached yesterday stays visible while today has no record yet; it
    drops to 0 once a whole day has passed without one.
    """
    rows = session.execute(
        select(DailyCheckin.date, DailyCheckin.kind)
        .where(DailyCheckin.date <= today)
        .order_by(DailyCheckin.date.desc())
        .execution_options(yield_per=400)
    )
    last: date | None = None
    today_kind: CheckinKind | None = None
    streak = 0
    expected = today
    for day, kind in rows:
        if last is None:
            last = day
            if day == today:
                today_kind = kind
            elif day == today - timedelta(days=1):
                expected = day
            else:
                break
        if day != expected:
            break
        streak += 1
        expected = day - timedelta(days=1)
    rows.close()
    return RecordDays(last=last, today_kind=today_kind, streak=streak)
