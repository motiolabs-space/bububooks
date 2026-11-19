"""Keeps the allocation ledger consistent with the transactions.

- Every `pemasukan` has one `income_allocations` row per fund of the strategy that
  covers its date. The automatic split floors each share and gives the remainder to
  the first fund; an override must total the income exactly.
- Every `pengeluaran` and `setoran` carries `fund_id`: the fund it draws from, in the
  strategy version that covers its date. Because the fund is stamped on the row, a
  later strategy or category change never moves the spending of earlier months.
- `pemasukan` and `transfer` rows carry no fund.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, delete, exists, insert, or_, select, update
from sqlalchemy.orm import Session

from bububook.models import Category, Fund, IncomeAllocation, LifePlan, Transaction
from bububook.models.enums import CategoryKind, TransactionType
from bububook.services.errors import InvalidInputError, NotFoundError
from bububook.services.money import format_rupiah, split_amount
from bububook.services.strategies import (
    Timeline,
    fallback_fund,
    load_timeline,
    ordered_funds,
    resolve_fund,
)

# Types whose amount leaves a fund.
SPENDING_TYPES = (TransactionType.PENGELUARAN, TransactionType.SETORAN)
_CHUNK = 500


@dataclass(frozen=True, slots=True)
class SyncResult:
    incomes_allocated: int
    expenses_stamped: int


def _automatic_rows(
    transaction_id: int, amount: int, when: date, timeline: Timeline
) -> list[dict[str, Any]]:
    strategy = timeline.at(when)
    if strategy is None or not strategy.funds:
        return []
    funds = ordered_funds(strategy)
    shares = split_amount(amount, [fund.percent for fund in funds])
    return [
        {
            "transaction_id": transaction_id,
            "fund_key": fund.key,
            "amount": share,
            "is_override": False,
        }
        for fund, share in zip(funds, shares, strict=True)
    ]


def _insert_allocations(session: Session, rows: Sequence[dict[str, Any]]) -> None:
    for start in range(0, len(rows), _CHUNK):
        session.execute(insert(IncomeAllocation), list(rows[start : start + _CHUNK]))


def _delete_allocations(session: Session, transaction_id: int) -> None:
    session.execute(
        delete(IncomeAllocation).where(IncomeAllocation.transaction_id == transaction_id)
    )


def allocation_rows(session: Session, transaction_id: int) -> Sequence[IncomeAllocation]:
    return session.scalars(
        select(IncomeAllocation)
        .where(IncomeAllocation.transaction_id == transaction_id)
        .order_by(IncomeAllocation.id)
        .execution_options(populate_existing=True)
    ).all()


# ---------------------------------------------------------------------------
# One transaction
# ---------------------------------------------------------------------------


def expense_fund_key(session: Session, category_id: int | None) -> str | None:
    """The fund key an expense in this category draws from. None: the fallback fund."""
    if category_id is None:
        return None
    category = session.get(Category, category_id)
    if category is None or category.kind != CategoryKind.EXPENSE:
        return None
    return category.fund_key


def refresh_transaction(
    session: Session,
    transaction: Transaction,
    *,
    timeline: Timeline | None = None,
    setoran_fund_key: str | None = None,
    keep_override: bool = False,
) -> None:
    """Bring the allocations and the fund of one transaction in line with its fields.

    Call it after a transaction is created or its amount, date, type, or category
    changes. `keep_override` keeps a hand-made split when it still fits (same total,
    every fund still exists on the new date); otherwise the automatic split returns.
    Does not commit.
    """
    session.flush()
    timeline = timeline or load_timeline(session)
    if transaction.type == TransactionType.PEMASUKAN:
        transaction.fund_id = None
        if keep_override and _override_still_fits(session, transaction, timeline):
            return
        _delete_allocations(session, transaction.id)
        _insert_allocations(
            session,
            _automatic_rows(transaction.id, transaction.amount, transaction.date, timeline),
        )
        return
    _delete_allocations(session, transaction.id)
    if transaction.type == TransactionType.PENGELUARAN:
        key = expense_fund_key(session, transaction.category_id)
    elif transaction.type == TransactionType.SETORAN:
        key = setoran_fund_key or _current_fund_key(session, transaction)
    else:
        transaction.fund_id = None
        return
    fund = timeline.fund_for(transaction.date, key)
    transaction.fund_id = fund.id if fund is not None else None


def _current_fund_key(session: Session, transaction: Transaction) -> str | None:
    if transaction.life_plan_id is not None:
        plan = session.get(LifePlan, transaction.life_plan_id)
        if plan is not None:
            return plan.fund_key
    if transaction.fund_id is not None:
        fund = session.get(Fund, transaction.fund_id)
        if fund is not None:
            return fund.key
    return None


def _override_still_fits(session: Session, transaction: Transaction, timeline: Timeline) -> bool:
    rows = allocation_rows(session, transaction.id)
    if not rows or not any(row.is_override for row in rows):
        return False
    strategy = timeline.at(transaction.date)
    if strategy is None:
        return False
    keys = {fund.key for fund in strategy.funds}
    return (
        sum(row.amount for row in rows) == transaction.amount
        and {row.fund_key for row in rows} == keys
    )


def _income(session: Session, transaction_id: int) -> Transaction:
    transaction = session.get(Transaction, transaction_id)
    if transaction is None:
        raise NotFoundError("Transaksi tidak ditemukan.")
    if transaction.type != TransactionType.PEMASUKAN:
        raise InvalidInputError("Hanya pemasukan yang dibagi ke Pos Dana.")
    return transaction


def set_override(
    session: Session, transaction_id: int, shares: Sequence[tuple[str, int]]
) -> Transaction:
    """Replace the split of one income by the user's own. It must total the income."""
    transaction = _income(session, transaction_id)
    apply_override(session, transaction, shares)
    session.commit()
    return transaction


def apply_override(
    session: Session,
    transaction: Transaction,
    shares: Sequence[tuple[str, int]],
    *,
    timeline: Timeline | None = None,
) -> None:
    """Validate and store a hand-made split. Does not commit."""
    session.flush()
    timeline = timeline or load_timeline(session)
    strategy = timeline.at(transaction.date)
    if strategy is None or not strategy.funds:
        raise InvalidInputError("Belum ada strategi alokasi.")
    funds = ordered_funds(strategy)
    known = {fund.key for fund in funds}
    amounts: dict[str, int] = {}
    for key, amount in shares:
        if key not in known:
            raise InvalidInputError(
                "Pos Dana tidak ada di strategi yang berlaku pada tanggal pemasukan ini."
            )
        if key in amounts:
            raise InvalidInputError("Setiap Pos Dana hanya boleh diisi satu kali.")
        if amount < 0:
            raise InvalidInputError("Jumlah per Pos Dana tidak boleh negatif.")
        amounts[key] = amount
    if sum(amounts.values()) != transaction.amount:
        raise InvalidInputError(
            "Total pembagian harus sama persis dengan pemasukannya, yaitu "
            f"{format_rupiah(transaction.amount)}."
        )
    _delete_allocations(session, transaction.id)
    _insert_allocations(
        session,
        [
            {
                "transaction_id": transaction.id,
                "fund_key": fund.key,
                "amount": amounts.get(fund.key, 0),
                "is_override": True,
            }
            for fund in funds
        ],
    )


def clear_override(session: Session, transaction_id: int) -> Transaction:
    """Back to the automatic split."""
    transaction = _income(session, transaction_id)
    refresh_transaction(session, transaction)
    session.commit()
    return transaction


# ---------------------------------------------------------------------------
# Many transactions
# ---------------------------------------------------------------------------


def _allocate_missing_incomes(session: Session, timeline: Timeline) -> int:
    has_allocation = exists().where(IncomeAllocation.transaction_id == Transaction.id)
    count = 0
    last_id = 0
    while True:
        incomes = session.execute(
            select(Transaction.id, Transaction.date, Transaction.amount)
            .where(
                Transaction.type == TransactionType.PEMASUKAN,
                ~has_allocation,
                Transaction.id > last_id,
            )
            .order_by(Transaction.id)
            .limit(_CHUNK)
        ).all()
        if not incomes:
            return count
        last_id = incomes[-1].id
        rows: list[dict[str, Any]] = []
        for income in incomes:
            rows += _automatic_rows(income.id, income.amount, income.date, timeline)
        if not rows:
            return count
        _insert_allocations(session, rows)
        count += len(incomes)


def _stamp_expenses(
    session: Session, timeline: Timeline, *, start: date | None, only_missing: bool
) -> int:
    """Set `fund_id` on `pengeluaran` rows from their category, one UPDATE per fund.

    `only_missing` leaves rows that already have a fund alone (history stays put);
    otherwise every row dated `start` or later is brought in line with its category.
    """
    categories = session.execute(select(Category.id, Category.kind, Category.fund_key)).all()
    changed = 0
    for first, after, strategy in timeline.intervals():
        if not strategy.funds:
            continue
        if start is not None and after is not None and after <= start:
            continue
        lower = first if start is None else (start if first is None else max(first, start))
        fallback = fallback_fund(strategy)
        by_fund: dict[int, list[int]] = defaultdict(list)
        for category in categories:
            key = category.fund_key if category.kind == CategoryKind.EXPENSE else None
            by_fund[resolve_fund(strategy, key, timeline.keymap(strategy)).id].append(category.id)
        by_fund.setdefault(fallback.id, [])
        for fund_id, category_ids in by_fund.items():
            in_fund: ColumnElement[bool] = Transaction.category_id.in_(category_ids)
            if fund_id == fallback.id:
                in_fund = or_(Transaction.category_id.is_(None), in_fund)
            conditions: list[ColumnElement[bool]] = [
                Transaction.type == TransactionType.PENGELUARAN,
                in_fund,
            ]
            if lower is not None:
                conditions.append(Transaction.date >= lower)
            if after is not None:
                conditions.append(Transaction.date < after)
            if only_missing:
                conditions.append(Transaction.fund_id.is_(None))
            else:
                conditions.append(
                    or_(Transaction.fund_id.is_(None), Transaction.fund_id != fund_id)
                )
            result = session.execute(
                update(Transaction)
                .where(*conditions)
                .values(fund_id=fund_id)
                .execution_options(synchronize_session=False)
            )
            changed += int(getattr(result, "rowcount", 0) or 0)
    return changed


def _expire_transactions(session: Session) -> None:
    # Rows were changed behind the back of the ORM: make loaded transactions read again.
    for instance in list(session.identity_map.values()):
        if isinstance(instance, Transaction):
            session.expire(instance)


def sync_ledger(session: Session) -> SyncResult:
    """Give every income its allocations and every expense its fund. Safe to repeat.

    Only fills what is missing, so it never rewrites history. It runs when the app
    starts, after an import, and after a categorization run. Commits.
    """
    session.flush()
    timeline = load_timeline(session)
    if not timeline.versions:
        # No strategy yet (a database that was never seeded): nothing to allocate to.
        session.commit()
        _expire_transactions(session)
        return SyncResult(0, 0)
    incomes = _allocate_missing_incomes(session, timeline)
    stamped = _stamp_expenses(session, timeline, start=None, only_missing=True)
    session.execute(
        update(Transaction)
        .where(
            Transaction.type.in_((TransactionType.PEMASUKAN, TransactionType.TRANSFER)),
            Transaction.fund_id.is_not(None),
        )
        .values(fund_id=None)
        .execution_options(synchronize_session=False)
    )
    session.commit()
    _expire_transactions(session)
    return SyncResult(incomes_allocated=incomes, expenses_stamped=stamped)


def restamp_expenses_from(session: Session, start: date) -> int:
    """Re-read the fund of every expense dated `start` or later from its category."""
    session.flush()
    changed = _stamp_expenses(session, load_timeline(session), start=start, only_missing=False)
    _expire_transactions(session)
    return changed


def resync_from(session: Session, start: date, keymap: dict[str, str]) -> None:
    """Apply a new strategy version to everything dated `start` or later.

    Automatic splits are recalculated, hand-made splits are moved to the funds that
    replace the old ones (same total), and expenses and deposits get the new funds.
    Earlier dates are not touched. Does not commit.
    """
    session.flush()
    timeline = load_timeline(session)
    if not timeline.versions:
        return

    # Incomes.
    incomes = session.execute(
        select(Transaction.id, Transaction.date, Transaction.amount).where(
            Transaction.type == TransactionType.PEMASUKAN, Transaction.date >= start
        )
    ).all()
    in_range = select(Transaction.id).where(
        Transaction.type == TransactionType.PEMASUKAN, Transaction.date >= start
    )
    overrides: dict[int, dict[str, int]] = defaultdict(dict)
    for row in session.execute(
        select(
            IncomeAllocation.transaction_id, IncomeAllocation.fund_key, IncomeAllocation.amount
        ).where(
            IncomeAllocation.transaction_id.in_(in_range), IncomeAllocation.is_override.is_(True)
        )
    ).all():
        overrides[row.transaction_id][row.fund_key] = row.amount
    session.execute(
        delete(IncomeAllocation)
        .where(IncomeAllocation.transaction_id.in_(in_range))
        .execution_options(synchronize_session=False)
    )
    rows: list[dict[str, Any]] = []
    for income in incomes:
        strategy = timeline.at(income.date)
        old = overrides.get(income.id)
        if old is None or strategy is None or sum(old.values()) != income.amount:
            rows += _automatic_rows(income.id, income.amount, income.date, timeline)
            continue
        moved: dict[str, int] = defaultdict(int)
        for key, amount in old.items():
            moved[resolve_fund(strategy, key, keymap).key] += amount
        rows += [
            {
                "transaction_id": income.id,
                "fund_key": fund.key,
                "amount": moved.get(fund.key, 0),
                "is_override": True,
            }
            for fund in ordered_funds(strategy)
        ]
    _insert_allocations(session, rows)

    # Expenses follow their category.
    _stamp_expenses(session, timeline, start=start, only_missing=False)

    # Deposits follow the fund they were recorded against (or the fund of their plan).
    fund_keys = {row.id: row.key for row in session.execute(select(Fund.id, Fund.key))}
    plan_keys = {
        row.id: row.fund_key for row in session.execute(select(LifePlan.id, LifePlan.fund_key))
    }
    deposits = session.execute(
        select(
            Transaction.id, Transaction.date, Transaction.fund_id, Transaction.life_plan_id
        ).where(Transaction.type == TransactionType.SETORAN, Transaction.date >= start)
    ).all()
    for deposit in deposits:
        strategy = timeline.at(deposit.date)
        if strategy is None or not strategy.funds:
            continue
        source: str | None = None
        if deposit.life_plan_id is not None:
            source = plan_keys.get(deposit.life_plan_id)
        if source is None and deposit.fund_id is not None:
            source = fund_keys.get(deposit.fund_id)
        fund = resolve_fund(strategy, source, keymap)
        if fund.id != deposit.fund_id:
            session.execute(
                update(Transaction)
                .where(Transaction.id == deposit.id)
                .values(fund_id=fund.id)
                .execution_options(synchronize_session=False)
            )
    _expire_transactions(session)
