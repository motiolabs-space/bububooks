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
from bububook.services.strategies import Timeline, load_timeline, ordered_funds, resolve_fund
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


def _between(first: date | None, after: date) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [Transaction.date < after]
    if first is not None:
        conditions.append(Transaction.date >= first)
    return conditions


def _net_between(session: Session, first: date | None, after: date) -> dict[str, int]:
    """Per fund key: everything allocated minus everything used from `first` to `after`."""
    net: dict[str, int] = defaultdict(int)
    if first is not None and first >= after:
        return net
    conditions = _between(first, after)
    for key, amount in allocated_by_fund(session, *conditions).items():
        net[key] += amount
    for key, (amount, _) in _used(session, *conditions).items():
        net[key] -= amount
    return net


def _own_key(timeline: Timeline, index: int, key: str) -> str:
    """A key stored on rows dated inside version `index`, as a key of that version.

    Rows are recorded with the keys of the version that covers their date, so this is
    the key itself. Only a row that names a fund the version does not have (data from
    outside the app) is sent to the fund that stands for it.
    """
    strategy = timeline.versions[index]
    if not strategy.funds or any(fund.key == key for fund in strategy.funds):
        return key
    return resolve_fund(strategy, key, timeline.keymap(strategy)).key


def _carry_in(
    session: Session, timeline: Timeline, index: int, month_start: date
) -> dict[str, int]:
    """What each carry-over fund of version `index` brings into the month.

    The balance is built version by version: the net of each version is added under the
    keys of that version, and on every change of version the balances move to the funds
    that replace the old ones (one step, with the map of the newer version). Money
    recorded under a key is therefore never sent through versions older than itself.

    A fund that resets monthly forgets its balance at each month end, so when its
    version ends only its last month can still matter to a later carry-over fund.
    """
    balance: dict[str, int] = defaultdict(int)
    for position in range(index + 1):
        version = timeline.versions[position]
        if position > 0:
            moved: dict[str, int] = defaultdict(int)
            for key, amount in balance.items():
                moved[timeline.carry_target(position - 1, position, key)] += amount
            balance = moved
        first = None if position == 0 else version.effective_from
        is_target = position == index
        after = month_start if is_target else timeline.versions[position + 1].effective_from
        resetting = {fund.key for fund in version.funds if not fund.carry_over}
        for key, amount in _net_between(session, first, after).items():
            balance[_own_key(timeline, position, key)] += amount
        for key in resetting:
            balance.pop(key, None)
        if resetting and not is_target:
            last_month = previous_month_start(after)
            if first is not None:
                last_month = max(last_month, first)
            for key, amount in _net_between(session, last_month, after).items():
                own = _own_key(timeline, position, key)
                if own in resetting:
                    balance[own] += amount
    carrying = {fund.key for fund in timeline.versions[index].funds if fund.carry_over}
    return {key: amount for key, amount in balance.items() if key in carrying}


def fund_summary(session: Session, month: str, *, timeline: Timeline | None = None) -> FundSummary:
    """Allocated, used, remaining, and percent used per Pos Dana for one month."""
    start, end = month_range(month)
    timeline = timeline or load_timeline(session)
    index = timeline.index_at(start)
    if index is None:
        return FundSummary(month=month, strategy=None, funds=[])
    strategy = timeline.versions[index]
    in_month = (Transaction.date >= start, Transaction.date < end)

    # Rows of the month carry the keys of the version that covers the month: no remap.
    allocated: dict[str, int] = defaultdict(int)
    for key, amount in allocated_by_fund(session, *in_month).items():
        allocated[_own_key(timeline, index, key)] += amount
    used: dict[str, int] = defaultdict(int)
    urgent: dict[str, int] = defaultdict(int)
    for key, (amount, emergency) in _used(session, *in_month).items():
        target = _own_key(timeline, index, key)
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


# The second part of the export: where each Pos Dana stood (PRD F3).
BALANCE_CSV_HEADER = (
    "bulan",
    "kode_pos_dana",
    "pos_dana",
    "saldo_awal",
    "alokasi",
    "terpakai",
    "saldo_akhir",
)
# "Every month" is the months that hold money in or out; a stray date far away must
# not turn the export into centuries of empty months.
MAX_EXPORT_MONTHS = 600


def _months_with_money(session: Session) -> list[str]:
    """Every month from the first income or expense to the last, oldest first."""
    first, last = session.execute(
        select(func.min(Transaction.date), func.max(Transaction.date)).where(
            Transaction.type.in_((TransactionType.PEMASUKAN, TransactionType.PENGELUARAN))
        )
    ).one()
    if first is None or last is None:
        return []
    months: list[str] = []
    year, month = last.year, last.month
    while (year, month) >= (first.year, first.month) and len(months) < MAX_EXPORT_MONTHS:
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return months[::-1]


def ledger_csv(session: Session, month: str | None) -> str:
    """The allocation ledger as CSV, in two parts with an empty line between them.

    First one line per income per Pos Dana. Then one line per Pos Dana per month with
    its opening balance, what was allocated to it, what was used, and its closing
    balance. `month` None means every month that holds an income or an expense.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    timeline = load_timeline(session)
    writer.writerow(CSV_HEADER)
    for income in ledger_incomes(session, month, timeline=timeline):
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
    writer.writerow(())
    writer.writerow(BALANCE_CSV_HEADER)
    for one_month in [month] if month is not None else _months_with_money(session):
        for fund in fund_summary(session, one_month, timeline=timeline).funds:
            writer.writerow(
                (
                    one_month,
                    fund.key,
                    _csv_text(fund.name),
                    fund.carry_in,
                    fund.allocated,
                    fund.used,
                    fund.remaining,
                )
            )
    return buffer.getvalue()
