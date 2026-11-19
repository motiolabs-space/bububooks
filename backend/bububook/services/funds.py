"""Pos Dana month view and the allocation ledger (PRD F2 rule 4 and 6, F3).

Everything is aggregated in SQL with date ranges; no per-transaction loop runs here,
so the cost does not grow with the number of rows in Python.
"""

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, case, func, select
from sqlalchemy.orm import Session

from bububook.models import AllocationStrategy, Fund, IncomeAllocation, Transaction
from bububook.models.enums import TransactionType
from bububook.services.ledger import SPENDING_TYPES
from bububook.services.money import share_bp
from bububook.services.strategies import Timeline, load_timeline, ordered_funds
from bububook.services.transactions import month_range


@dataclass(frozen=True, slots=True)
class FundMonth:
    key: str
    name: str
    color: str | None
    icon: str | None
    sort_order: int
    carry_over: bool
    planned_percent: int
    actual_percent: int | None
    carry_in: int
    allocated: int
    used: int
    used_emergency: int
    remaining: int
    percent_used: int | None
    is_negative: bool


@dataclass(frozen=True, slots=True)
class FundSummary:
    month: str
    strategy: AllocationStrategy | None
    funds: list[FundMonth]

    @property
    def total_allocated(self) -> int:
        return sum(fund.allocated for fund in self.funds)

    @property
    def total_used(self) -> int:
        return sum(fund.used for fund in self.funds)


def previous_month_start(first_day: date) -> date:
    if first_day.month == 1:
        return date(first_day.year - 1, 12, 1)
    return date(first_day.year, first_day.month - 1, 1)


def allocated_by_fund(session: Session, *conditions: ColumnElement[bool]) -> dict[str, int]:
    rows = session.execute(
        select(IncomeAllocation.fund_key, func.sum(IncomeAllocation.amount))
        .join(Transaction, Transaction.id == IncomeAllocation.transaction_id)
        .where(Transaction.type == TransactionType.PEMASUKAN, *conditions)
        .group_by(IncomeAllocation.fund_key)
    ).all()
    return {key: int(total or 0) for key, total in rows}


def _used(session: Session, *conditions: ColumnElement[bool]) -> dict[str, tuple[int, int]]:
    """Per fund key: (rupiah that left the fund, the part of it flagged Darurat)."""
    emergency = case((Transaction.is_emergency.is_(True), Transaction.amount), else_=0)
    rows = session.execute(
        select(Fund.key, func.sum(Transaction.amount), func.sum(emergency))
        .join(Fund, Fund.id == Transaction.fund_id)
        .where(Transaction.type.in_(SPENDING_TYPES), *conditions)
        .group_by(Fund.key)
    ).all()
    return {key: (-int(total or 0), -int(urgent or 0)) for key, total, urgent in rows}


def _net_before(session: Session, before: date) -> dict[str, int]:
    """Per fund key: everything allocated minus everything used before a date."""
    net: dict[str, int] = defaultdict(int)
    for key, amount in allocated_by_fund(session, Transaction.date < before).items():
        net[key] += amount
    for key, (amount, _) in _used(session, Transaction.date < before).items():
        net[key] -= amount
    return net


def _reset_point(timeline: Timeline, index: int, key: str) -> date | None:
    """First day of the last month in which the fund `key` was reset monthly, if ever.

    A fund that resets monthly forgets its balance at each month end, so only its last
    such month can still matter to a later month that carries over.
    """
    for position in range(index - 1, -1, -1):
        for fund in timeline.versions[position].funds:
            if fund.key == key and not fund.carry_over:
                return previous_month_start(timeline.versions[position + 1].effective_from)
    return None


def _carry_in(
    session: Session, timeline: Timeline, index: int, month_start: date
) -> dict[str, int]:
    strategy = timeline.versions[index]
    carrying = {fund.key for fund in strategy.funds if fund.carry_over}
    if not carrying:
        return {}
    before = _net_before(session, month_start)
    cache: dict[date, dict[str, int]] = {}
    carry: dict[str, int] = defaultdict(int)
    for key, amount in before.items():
        target = timeline.carry_target(index, key)
        if target not in carrying:
            continue
        reset = _reset_point(timeline, index, key)
        if reset is not None:
            if reset not in cache:
                cache[reset] = _net_before(session, reset)
            amount -= cache[reset].get(key, 0)
        carry[target] += amount
    return carry


def fund_summary(session: Session, month: str, *, timeline: Timeline | None = None) -> FundSummary:
    """Allocated, used, remaining, and percent used per Pos Dana for one month."""
    start, end = month_range(month)
    timeline = timeline or load_timeline(session)
    index = timeline.index_at(start)
    if index is None:
        return FundSummary(month=month, strategy=None, funds=[])
    strategy = timeline.versions[index]
    in_month = (Transaction.date >= start, Transaction.date < end)

    allocated: dict[str, int] = defaultdict(int)
    for key, amount in allocated_by_fund(session, *in_month).items():
        allocated[timeline.carry_target(index, key)] += amount
    used: dict[str, int] = defaultdict(int)
    urgent: dict[str, int] = defaultdict(int)
    for key, (amount, emergency) in _used(session, *in_month).items():
        target = timeline.carry_target(index, key)
        used[target] += amount
        urgent[target] += emergency
    carry = _carry_in(session, timeline, index, start)

    total_used = sum(used.values())
    funds: list[FundMonth] = []
    for fund in ordered_funds(strategy):
        carry_in = carry.get(fund.key, 0)
        available = carry_in + allocated[fund.key]
        remaining = available - used[fund.key]
        funds.append(
            FundMonth(
                key=fund.key,
                name=fund.name,
                color=fund.color,
                icon=fund.icon,
                sort_order=fund.sort_order,
                carry_over=fund.carry_over,
                planned_percent=fund.percent,
                actual_percent=share_bp(used[fund.key], total_used),
                carry_in=carry_in,
                allocated=allocated[fund.key],
                used=used[fund.key],
                used_emergency=urgent[fund.key],
                remaining=remaining,
                percent_used=share_bp(used[fund.key], available) if used[fund.key] else 0,
                is_negative=remaining < 0,
            )
        )
    return FundSummary(month=month, strategy=strategy, funds=funds)


# ---------------------------------------------------------------------------
# Allocation ledger
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LedgerShare:
    fund_key: str
    fund_name: str
    amount: int


@dataclass(frozen=True, slots=True)
class LedgerIncome:
    transaction_id: int
    date: date
    description: str
    amount: int
    is_override: bool
    allocations: list[LedgerShare]


def ledger_incomes(
    session: Session, month: str | None, *, timeline: Timeline | None = None
) -> list[LedgerIncome]:
    """Each income with its split, oldest first. `month` None means every month."""
    timeline = timeline or load_timeline(session)
    conditions: list[ColumnElement[bool]] = [Transaction.type == TransactionType.PEMASUKAN]
    if month is not None:
        start, end = month_range(month)
        conditions += [Transaction.date >= start, Transaction.date < end]
    incomes = session.execute(
        select(Transaction.id, Transaction.date, Transaction.description, Transaction.amount)
        .where(*conditions)
        .order_by(Transaction.date, Transaction.id)
    ).all()
    shares: dict[int, list[Any]] = defaultdict(list)
    for row in session.execute(
        select(
            IncomeAllocation.transaction_id,
            IncomeAllocation.fund_key,
            IncomeAllocation.amount,
            IncomeAllocation.is_override,
        )
        .join(Transaction, Transaction.id == IncomeAllocation.transaction_id)
        .where(*conditions)
        .order_by(IncomeAllocation.id)
    ).all():
        shares[row.transaction_id].append(row)

    result: list[LedgerIncome] = []
    for income in incomes:
        strategy = timeline.at(income.date)
        funds = ordered_funds(strategy) if strategy is not None else []
        names = {fund.key: fund.name for fund in funds}
        order = {fund.key: position for position, fund in enumerate(funds)}
        rows = sorted(shares.get(income.id, []), key=lambda row: order.get(row.fund_key, 99))
        result.append(
            LedgerIncome(
                transaction_id=income.id,
                date=income.date,
                description=income.description,
                amount=income.amount,
                is_override=any(row.is_override for row in rows),
                allocations=[
                    LedgerShare(row.fund_key, names.get(row.fund_key, row.fund_key), row.amount)
                    for row in rows
                ],
            )
        )
    return result


CSV_HEADER = (
    "tanggal",
    "deskripsi",
    "pemasukan",
    "kode_pos_dana",
    "pos_dana",
    "alokasi",
    "diubah_manual",
)


def _csv_text(value: str) -> str:
    """A spreadsheet must never read a description as a formula."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def ledger_csv(session: Session, month: str | None) -> str:
    """The allocation ledger as CSV: one line per income per Pos Dana."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for income in ledger_incomes(session, month):
        for share in income.allocations:
            writer.writerow(
                (
                    income.date.isoformat(),
                    _csv_text(income.description),
                    income.amount,
                    share.fund_key,
                    _csv_text(share.fund_name),
                    share.amount,
                    "ya" if income.is_override else "tidak",
                )
            )
    return buffer.getvalue()
