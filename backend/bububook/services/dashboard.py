"""Dashboard aggregation (PRD F7).

Month totals and fund figures are summed by the database over date ranges, using the
indexes on (type, date) and (fund_id, date). Nothing loops over transactions here, so
the page stays fast with tens of thousands of rows (PRD: under 1 second with 50.000).
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from bububook.models import Transaction
from bububook.models.enums import LifePlanStatus, TransactionType
from bububook.services import plans as plan_service
from bububook.services import reminders as reminder_service
from bububook.services.funds import FundSummary, fund_summary
from bububook.services.strategies import load_timeline
from bububook.services.transactions import month_range


@dataclass(frozen=True, slots=True)
class MonthTotals:
    pemasukan: int
    pengeluaran: int
    setoran: int
    # Income minus expenses minus deposits: what is not spent and not set aside.
    sisa: int
    # Every row of the month, whatever its type.
    transaction_count: int
    # Only the `pengeluaran` rows: the number shown under the Pengeluaran total.
    expense_count: int


@dataclass(frozen=True, slots=True)
class Dashboard:
    month: str
    today: date
    totals: MonthTotals
    funds: FundSummary
    plans: list[plan_service.PlanView]
    fund_warnings: list[plan_service.FundWarning]
    reminders: list[reminder_service.ReminderView]


def month_totals(session: Session, month: str) -> MonthTotals:
    start, end = month_range(month)
    sums: dict[TransactionType, int] = {}
    counts: dict[TransactionType, int] = {}
    count = 0
    for kind, total, rows in session.execute(
        select(Transaction.type, func.sum(Transaction.amount), func.count())
        .where(Transaction.date >= start, Transaction.date < end)
        .group_by(Transaction.type)
    ).all():
        sums[kind] = int(total or 0)
        counts[kind] = rows
        count += rows
    income = sums.get(TransactionType.PEMASUKAN, 0)
    spent = -sums.get(TransactionType.PENGELUARAN, 0)
    deposited = -sums.get(TransactionType.SETORAN, 0)
    return MonthTotals(
        pemasukan=income,
        pengeluaran=spent,
        setoran=deposited,
        sisa=income - spent - deposited,
        transaction_count=count,
        expense_count=counts.get(TransactionType.PENGELUARAN, 0),
    )


def build_dashboard(session: Session, *, today: date, month: str | None = None) -> Dashboard:
    month = month or f"{today:%Y-%m}"
    timeline = load_timeline(session)
    views = [
        plan_service.view_of(plan, today)
        for plan in plan_service.list_plans(session)
        if plan.status != LifePlanStatus.ARCHIVED
    ]
    return Dashboard(
        month=month,
        today=today,
        totals=month_totals(session, month),
        funds=fund_summary(session, month, timeline=timeline),
        plans=views,
        fund_warnings=plan_service.fund_warnings(session, views, today),
        reminders=reminder_service.due_reminders(session, today),
    )
