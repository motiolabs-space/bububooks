"""Rencana Keuangan (PRD F4): required monthly saving, on-track badge, contributions.

All amounts are integer rupiah. The required saving is rounded up, so paying it every
remaining month always reaches the target.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from bububook.core.db import local_date
from bububook.models import LifePlan, Transaction
from bububook.models.enums import LifePlanStatus, TransactionType
from bububook.schemas.plans import ContributionCreate, LifePlanCreate, LifePlanUpdate
from bububook.schemas.transactions import TransactionCreate
from bububook.services import transactions as transaction_service
from bububook.services.errors import InvalidInputError, NotFoundError
from bububook.services.funds import previous_month_start
from bububook.services.money import TOTAL_BASIS_POINTS, ceil_div
from bububook.services.strategies import active_fund_keys, get_active_strategy

MAX_CHECKLIST_MONTHS = 1200


class PlanBadge(StrEnum):
    ON_TRACK = "sesuai_rencana"
    BEHIND = "tertinggal"
    REACHED = "tercapai"


class MonthState(StrEnum):
    DONE = "done"
    MISSED = "missed"
    PENDING = "pending"  # the current month, nothing paid in yet
    UPCOMING = "upcoming"


# ---------------------------------------------------------------------------
# Math
# ---------------------------------------------------------------------------


def months_between(start: date, end: date) -> int:
    """Months from `start` to `end`, rounded up. Zero or negative when `end` has come."""
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day > start.day:
        months += 1
    return months


def full_months_between(start: date, end: date) -> int:
    """Whole months that have passed from `start` to `end` (never negative)."""
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return max(months, 0)


def required_monthly_saving(
    target_amount: int, saved_amount: int, target_date: date, today: date
) -> int:
    """(target - saved) / months remaining, as whole rupiah rounded up.

    Zero when the target is reached. When the target date is today or has passed there
    are no months left to spread over, so everything still missing is due now.
    """
    missing = target_amount - saved_amount
    if missing <= 0:
        return 0
    months = months_between(today, target_date)
    if months <= 0:
        return missing
    return ceil_div(missing, months)


def expected_saved(target_amount: int, start: date, target_date: date, today: date) -> int:
    """Where a straight line from Rp0 at `start` to the target on its date is today."""
    total = max(months_between(start, target_date), 1)
    elapsed = min(full_months_between(start, today), total)
    return target_amount * elapsed // total


def badge_for(
    target_amount: int, saved_amount: int, start: date, target_date: date, today: date
) -> PlanBadge:
    if saved_amount >= target_amount:
        return PlanBadge.REACHED
    if today > target_date:
        return PlanBadge.BEHIND
    if saved_amount >= expected_saved(target_amount, start, target_date, today):
        return PlanBadge.ON_TRACK
    return PlanBadge.BEHIND


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PlanView:
    plan: LifePlan
    remaining_amount: int
    months_remaining: int
    required_monthly: int
    progress_bp: int
    badge: PlanBadge
    is_overdue: bool


@dataclass(frozen=True, slots=True)
class PlanMonth:
    month: str
    planned_cumulative: int
    contributed: int
    # Null for months that have not come yet.
    actual_cumulative: int | None
    state: MonthState


@dataclass(frozen=True, slots=True)
class FundWarning:
    """The plans of one Pos Dana need more per month than the fund receives."""

    fund_key: str
    required_total: int
    # The planned share: `fund_percent` of `basis_income`, whole rupiah rounded down.
    monthly_allocation: int
    basis_month: str
    # Basis points of the fund in the strategy in force today.
    fund_percent: int
    # Everything that came in during `basis_month`.
    basis_income: int


def view_of(plan: LifePlan, today: date) -> PlanView:
    missing = max(plan.target_amount - plan.saved_amount, 0)
    progress = 0
    if plan.target_amount > 0:
        progress = min(
            plan.saved_amount * TOTAL_BASIS_POINTS // plan.target_amount, TOTAL_BASIS_POINTS
        )
    return PlanView(
        plan=plan,
        remaining_amount=missing,
        months_remaining=max(months_between(today, plan.target_date), 0),
        required_monthly=required_monthly_saving(
            plan.target_amount, plan.saved_amount, plan.target_date, today
        ),
        progress_bp=progress,
        badge=badge_for(
            plan.target_amount,
            plan.saved_amount,
            local_date(plan.created_at),
            plan.target_date,
            today,
        ),
        is_overdue=missing > 0 and today >= plan.target_date,
    )


def list_plans(session: Session) -> Sequence[LifePlan]:
    return session.scalars(
        select(LifePlan).order_by(LifePlan.priority, LifePlan.target_date, LifePlan.id)
    ).all()


def get_plan(session: Session, plan_id: int) -> LifePlan:
    plan = session.get(LifePlan, plan_id)
    if plan is None:
        raise NotFoundError("Rencana tidak ditemukan.")
    return plan


def fund_warnings(session: Session, views: Sequence[PlanView], today: date) -> list[FundWarning]:
    """PRD F4: warn when the plans of a fund need more than its monthly allocation.

    The monthly allocation is the *planned* share of the fund: its percentage in the
    strategy in force today, applied to everything that came in this month (before the
    first income of the month: last month). What the fund really received is not used,
    because one income with a hand-made split (a bonus sent whole to one fund) would
    make its "jatah per bulan" look far larger, or smaller, than it normally is. With
    no income in either month there is nothing to compare with, so no warning is given.

    Plans name their fund with the keys of the strategy in force today, and so does
    this share, so last month still compares after a strategy change.
    """
    needed: dict[str, int] = defaultdict(int)
    for view in views:
        if view.plan.status == LifePlanStatus.ACTIVE:
            needed[view.plan.fund_key] += view.required_monthly
    if not any(needed.values()):
        return []
    strategy = get_active_strategy(session)
    if strategy is None:
        return []
    percents = {fund.key: fund.percent for fund in strategy.funds}
    this_month = today.replace(day=1)
    income = 0
    basis = this_month
    for start in (this_month, previous_month_start(this_month)):
        end = (
            date(start.year + 1, 1, 1)
            if start.month == 12
            else date(start.year, start.month + 1, 1)
        )
        income = int(
            session.scalar(
                select(func.coalesce(func.sum(Transaction.amount), 0)).where(
                    Transaction.type == TransactionType.PEMASUKAN,
                    Transaction.date >= start,
                    Transaction.date < end,
                )
            )
            or 0
        )
        basis = start
        if income > 0:
            break
    if income <= 0:
        return []
    warnings: list[FundWarning] = []
    for key, total in sorted(needed.items()):
        percent = percents.get(key, 0)
        share = income * percent // TOTAL_BASIS_POINTS
        if total > share:
            warnings.append(FundWarning(key, total, share, f"{basis:%Y-%m}", percent, income))
    return warnings


def _month_key(when: date) -> str:
    return f"{when:%Y-%m}"


def plan_months(session: Session, plan: LifePlan, today: date) -> list[PlanMonth]:
    """Planned against actual per month, and whether a contribution was made."""
    start = local_date(plan.created_at).replace(day=1)
    last = max(plan.target_date.replace(day=1), start)
    total = (last.year - start.year) * 12 + (last.month - start.month) + 1
    total = min(total, MAX_CHECKLIST_MONTHS)
    contributed: dict[str, int] = defaultdict(int)
    for when, amount in session.execute(
        select(Transaction.date, Transaction.amount).where(
            Transaction.life_plan_id == plan.id, Transaction.type == TransactionType.SETORAN
        )
    ).all():
        contributed[_month_key(when)] += -amount
    # Money the plan already had that did not come through a recorded contribution.
    running = plan.saved_amount - sum(contributed.values())
    current = _month_key(today)
    months: list[PlanMonth] = []
    cursor = start
    for number in range(1, total + 1):
        key = _month_key(cursor)
        paid = contributed.get(key, 0)
        if key <= current:
            running += paid
        if paid > 0:
            state = MonthState.DONE
        elif key < current:
            state = MonthState.MISSED
        elif key == current:
            state = MonthState.PENDING
        else:
            state = MonthState.UPCOMING
        months.append(
            PlanMonth(
                month=key,
                planned_cumulative=plan.target_amount * number // total,
                contributed=paid,
                actual_cumulative=running if key <= current else None,
                state=state,
            )
        )
        cursor = (
            date(cursor.year + 1, 1, 1)
            if cursor.month == 12
            else date(cursor.year, cursor.month + 1, 1)
        )
    return months


# ---------------------------------------------------------------------------
# Changes
# ---------------------------------------------------------------------------


def _check_fund(session: Session, fund_key: str) -> None:
    if fund_key not in active_fund_keys(session):
        raise InvalidInputError("Pos Dana tidak ada di strategi alokasi yang aktif.")


def _settle_status(plan: LifePlan) -> None:
    if plan.status == LifePlanStatus.ACTIVE and plan.saved_amount >= plan.target_amount:
        plan.status = LifePlanStatus.ACHIEVED
    elif plan.status == LifePlanStatus.ACHIEVED and plan.saved_amount < plan.target_amount:
        plan.status = LifePlanStatus.ACTIVE


def create_plan(session: Session, data: LifePlanCreate) -> LifePlan:
    _check_fund(session, data.fund_key)
    plan = LifePlan(
        name=data.name,
        target_amount=data.target_amount,
        target_date=data.target_date,
        saved_amount=data.saved_amount,
        priority=data.priority,
        status=LifePlanStatus.ACTIVE,
        fund_key=data.fund_key,
    )
    _settle_status(plan)
    session.add(plan)
    session.commit()
    return plan


def update_plan(session: Session, plan_id: int, data: LifePlanUpdate) -> LifePlan:
    plan = get_plan(session, plan_id)
    changes = data.model_dump(exclude_unset=True)
    if any(value is None for value in changes.values()):
        raise InvalidInputError("Isian rencana tidak boleh dikosongkan.")
    if "fund_key" in changes and changes["fund_key"] != plan.fund_key:
        _check_fund(session, changes["fund_key"])
        linked = session.scalar(
            select(func.count()).select_from(Transaction).where(Transaction.life_plan_id == plan.id)
        )
        if linked:
            raise InvalidInputError(
                "Rencana ini sudah punya setoran, jadi Pos Dana sumbernya tidak bisa diganti."
            )
    for name, value in changes.items():
        setattr(plan, name, value)
    if changes.get("status") != LifePlanStatus.ARCHIVED:
        _settle_status(plan)
    session.commit()
    return plan


def contribute(
    session: Session, plan_id: int, data: ContributionCreate, *, today: date
) -> Transaction:
    """`Setor ke rencana ini`: a `setoran` taken from the Pos Dana of the plan."""
    plan = get_plan(session, plan_id)
    return transaction_service.create_transaction(
        session,
        TransactionCreate(
            date=data.date or today,
            type=TransactionType.SETORAN,
            amount=data.amount,
            description=data.description or f"Setoran {plan.name}",
            account_id=data.account_id,
            life_plan_id=plan.id,
        ),
        today=today,
    )
