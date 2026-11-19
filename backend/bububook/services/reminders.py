"""Income and second income reminders (PRD F5)."""

import calendar
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from bububook.models import IncomeReminder
from bububook.models.enums import Cadence
from bububook.schemas.plans import ReminderCreate, ReminderUpdate
from bububook.services.errors import InvalidInputError, NotFoundError

LATEST_DUE = date(2999, 12, 31)


class ReminderState(StrEnum):
    OVERDUE = "overdue"
    DUE = "due"
    UPCOMING = "upcoming"


@dataclass(frozen=True, slots=True)
class ReminderView:
    reminder: IncomeReminder
    state: ReminderState
    days_overdue: int


def add_months(when: date, months: int) -> date:
    """The same day `months` later; a day the month does not have becomes its last day."""
    index = when.year * 12 + (when.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(when.day, calendar.monthrange(year, month)[1]))


def next_occurrence(when: date, cadence: Cadence) -> date:
    if cadence == Cadence.DAILY:
        return when + timedelta(days=1)
    if cadence == Cadence.WEEKLY:
        return when + timedelta(days=7)
    if cadence == Cadence.MONTHLY:
        return add_months(when, 1)
    return add_months(when, 12)


def view_of(reminder: IncomeReminder, today: date) -> ReminderView:
    if reminder.next_due < today:
        return ReminderView(reminder, ReminderState.OVERDUE, (today - reminder.next_due).days)
    if reminder.next_due == today:
        return ReminderView(reminder, ReminderState.DUE, 0)
    return ReminderView(reminder, ReminderState.UPCOMING, 0)


def list_reminders(session: Session) -> Sequence[IncomeReminder]:
    return session.scalars(
        select(IncomeReminder).order_by(IncomeReminder.next_due, IncomeReminder.id)
    ).all()


def due_reminders(session: Session, today: date) -> list[ReminderView]:
    """Reminders that are due today or overdue, oldest first (for the dashboard)."""
    rows = session.scalars(
        select(IncomeReminder)
        .where(IncomeReminder.next_due <= today)
        .order_by(IncomeReminder.next_due, IncomeReminder.id)
    ).all()
    return [view_of(row, today) for row in rows]


def get_reminder(session: Session, reminder_id: int) -> IncomeReminder:
    reminder = session.get(IncomeReminder, reminder_id)
    if reminder is None:
        raise NotFoundError("Pengingat tidak ditemukan.")
    return reminder


def create_reminder(session: Session, data: ReminderCreate) -> IncomeReminder:
    reminder = IncomeReminder(
        name=data.name,
        kind=data.kind,
        cadence=data.cadence,
        expected_amount=data.expected_amount,
        next_due=data.next_due,
    )
    session.add(reminder)
    session.commit()
    return reminder


def update_reminder(session: Session, reminder_id: int, data: ReminderUpdate) -> IncomeReminder:
    reminder = get_reminder(session, reminder_id)
    changes = data.model_dump(exclude_unset=True)
    for name, value in changes.items():
        if value is None:
            raise InvalidInputError("Isian pengingat tidak boleh dikosongkan.")
        setattr(reminder, name, value)
    session.commit()
    return reminder


def delete_reminder(session: Session, reminder_id: int) -> None:
    session.delete(get_reminder(session, reminder_id))
    session.commit()


def mark_received(session: Session, reminder_id: int, *, today: date) -> IncomeReminder:
    """The income came in: move the reminder to its next date that is not in the past."""
    reminder = get_reminder(session, reminder_id)
    due = next_occurrence(reminder.next_due, reminder.cadence)
    while due < today and due < LATEST_DUE:
        due = next_occurrence(due, reminder.cadence)
    reminder.next_due = min(due, LATEST_DUE)
    session.commit()
    return reminder
