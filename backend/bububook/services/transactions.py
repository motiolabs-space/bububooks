"""Transactions: the filtered list, records made by hand, edits, and deleting.

Every change goes through `ledger.refresh_transaction`, so an income always has its
allocations and an expense or deposit always has its fund.
"""

import hashlib
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from bububook.ai.base import AIProvider
from bububook.models import Account, Category, LifePlan, Transaction
from bububook.models.enums import (
    CategorizedBy,
    CategoryKind,
    LifePlanStatus,
    Scope,
    TransactionType,
)
from bububook.schemas.transactions import RuleSuggestion, TransactionCreate, TransactionUpdate
from bububook.services import checkins, ledger
from bububook.services.categorize import (
    categorize_one,
    fold,
    load_catalog,
    suggest_rule_pattern,
)
from bububook.services.errors import InvalidInputError, NotFoundError
from bububook.services.strategies import Timeline, load_timeline

_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
MAX_PAGE = 500

# Which kinds of category a transaction type may carry.
_KINDS_FOR_TYPE: dict[TransactionType, tuple[CategoryKind, ...]] = {
    TransactionType.PENGELUARAN: (CategoryKind.EXPENSE, CategoryKind.TRANSFER),
    TransactionType.PEMASUKAN: (CategoryKind.INCOME, CategoryKind.TRANSFER),
    TransactionType.SETORAN: (CategoryKind.EXPENSE, CategoryKind.TRANSFER),
    TransactionType.TRANSFER: (CategoryKind.TRANSFER,),
}

MSG_FUND_NOT_ON_DATE = "Pos Dana tidak ada di strategi yang berlaku pada tanggal setoran ini."
MSG_PLAN_FUND = "Setoran ke rencana diambil dari Pos Dana rencana itu."


@dataclass(frozen=True, slots=True)
class TransactionFilters:
    month: str | None = None
    account_id: int | None = None
    category_id: int | None = None
    scope: Scope | None = None
    search: str | None = None


def month_range(month: str) -> tuple[date, date]:
    """First day of the month and first day of the next one, from `YYYY-MM`."""
    match = _MONTH.match(month)
    if match is None:
        raise InvalidInputError("Bulan harus ditulis YYYY-MM, misalnya 2026-11.")
    year, number = int(match.group(1)), int(match.group(2))
    if not 1 <= year <= 9998:
        raise InvalidInputError("Bulan harus ditulis YYYY-MM, misalnya 2026-11.")
    start = date(year, number, 1)
    end = date(year + 1, 1, 1) if number == 12 else date(year, number + 1, 1)
    return start, end


def _like_pattern(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _conditions(session: Session, filters: TransactionFilters) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if filters.month:
        start, end = month_range(filters.month)
        conditions += [Transaction.date >= start, Transaction.date < end]
    if filters.account_id is not None:
        conditions.append(Transaction.account_id == filters.account_id)
    if filters.category_id is not None:
        # A parent category also shows what is filed under its subcategories.
        children = session.scalars(
            select(Category.id).where(Category.parent_id == filters.category_id)
        ).all()
        conditions.append(Transaction.category_id.in_([filters.category_id, *children]))
    if filters.scope is not None:
        conditions.append(Transaction.scope == filters.scope)
    if filters.search and filters.search.strip():
        conditions.append(
            func.lower(Transaction.description).like(
                _like_pattern(filters.search.strip().lower()), escape="\\"
            )
        )
    return conditions


def list_transactions(
    session: Session, filters: TransactionFilters, *, limit: int = 100, offset: int = 0
) -> tuple[Sequence[Transaction], int]:
    """One page, newest first, and the number of rows that match the filters."""
    conditions = _conditions(session, filters)
    total = session.scalar(select(func.count()).select_from(Transaction).where(*conditions)) or 0
    rows = session.scalars(
        select(Transaction)
        .where(*conditions)
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(min(max(limit, 1), MAX_PAGE))
        .offset(max(offset, 0))
    ).all()
    return rows, total


def get_transaction(session: Session, transaction_id: int) -> Transaction:
    transaction = session.get(Transaction, transaction_id)
    if transaction is None:
        raise NotFoundError("Transaksi tidak ditemukan.")
    return transaction


def _suggest_rule(session: Session, transaction: Transaction) -> RuleSuggestion | None:
    """Offer a rule for the correction just made, unless the rules already say the same."""
    if transaction.category_id is None:
        return None
    pattern = suggest_rule_pattern(transaction.description)
    if pattern is None:
        return None
    existing = load_catalog(session).user_rule(fold(transaction.description), transaction.amount)
    if existing is not None and existing.category_id == transaction.category_id:
        return None
    return RuleSuggestion(pattern=pattern, category_id=transaction.category_id)


def _signed(kind: TransactionType, amount: int, *, incoming: bool = False) -> int:
    """Stored amounts are signed: money out is negative."""
    if kind == TransactionType.PEMASUKAN:
        return amount
    if kind == TransactionType.TRANSFER:
        return amount if incoming else -amount
    return -amount


def _check_category(session: Session, category_id: int, kind: TransactionType) -> None:
    category = session.get(Category, category_id)
    if category is None:
        raise InvalidInputError("Kategori tidak ditemukan.")
    if category.kind not in _KINDS_FOR_TYPE[kind]:
        raise InvalidInputError("Kategori ini tidak cocok dengan jenis transaksinya.")


def _check_fund_on_date(timeline: Timeline, when: date, fund_key: str) -> None:
    strategy = timeline.at(when)
    if strategy is None or all(fund.key != fund_key for fund in strategy.funds):
        raise InvalidInputError(MSG_FUND_NOT_ON_DATE)


def adjust_plan(session: Session, plan_id: int | None, delta: int) -> None:
    """Move the saved amount of a plan when a deposit to it appears, changes, or goes."""
    if plan_id is None or delta == 0:
        return
    plan = session.get(LifePlan, plan_id)
    if plan is None:
        return
    plan.saved_amount = max(plan.saved_amount + delta, 0)
    if plan.status == LifePlanStatus.ACTIVE and plan.saved_amount >= plan.target_amount:
        plan.status = LifePlanStatus.ACHIEVED
    elif plan.status == LifePlanStatus.ACHIEVED and plan.saved_amount < plan.target_amount:
        plan.status = LifePlanStatus.ACTIVE


def latest_allowed_date(today: date) -> date:
    """The last date a transaction may have: one year after today."""
    try:
        return today.replace(year=today.year + 1)
    except ValueError:  # 29 February
        return today.replace(year=today.year + 1, day=28)


def check_not_far_ahead(when: date, today: date) -> None:
    """A date years ahead is a typo (2031 for 2026), and it would hide the record from
    every month the user looks at. Dates up to a year ahead stay possible."""
    latest = latest_allowed_date(today)
    if when > latest:
        raise InvalidInputError(
            "Tanggal transaksi terlalu jauh di depan. Paling jauh setahun dari hari ini "
            f"({latest:%d-%m-%Y}). Coba periksa lagi tahunnya, ya."
        )


def create_transaction(
    session: Session,
    data: TransactionCreate,
    *,
    today: date | None = None,
    ai: AIProvider | None = None,
) -> Transaction:
    """Record one transaction by hand. An income is split into its Pos Dana right away.

    `today` is the day of the recording: it feeds Bubu, whatever date the transaction has.
    An income or expense saved without a category ("Otomatis") is categorized here, the
    way an imported row is: user rules, keywords, `ai` when it is on, then the fallback.
    """
    check_not_far_ahead(data.date, today or checkins.current_day())
    if data.account_id is not None and session.get(Account, data.account_id) is None:
        raise InvalidInputError("Akun tidak ditemukan.")
    if data.category_id is not None:
        _check_category(session, data.category_id, data.type)
    if data.type != TransactionType.PEMASUKAN and data.allocations is not None:
        raise InvalidInputError("Hanya pemasukan yang dibagi ke Pos Dana.")
    if data.type != TransactionType.TRANSFER and data.direction is not None:
        raise InvalidInputError("Arah uang hanya diisi untuk transfer.")

    timeline = load_timeline(session)
    fund_key: str | None = None
    plan: LifePlan | None = None
    if data.type == TransactionType.SETORAN:
        if data.life_plan_id is not None:
            plan = session.get(LifePlan, data.life_plan_id)
            if plan is None:
                raise InvalidInputError("Rencana tidak ditemukan.")
            if plan.status == LifePlanStatus.ARCHIVED:
                raise InvalidInputError("Rencana ini sudah diarsipkan.")
            if data.fund_key is not None and data.fund_key != plan.fund_key:
                raise InvalidInputError(MSG_PLAN_FUND)
            # The plan names its fund with the key of today; a back-dated deposit
            # draws from the fund that stood for it on that date.
            fund_key = ledger.plan_fund_key_on(timeline, data.date, plan)
        elif data.fund_key is not None:
            fund_key = data.fund_key
            _check_fund_on_date(timeline, data.date, fund_key)
        else:
            raise InvalidInputError("Pilih Pos Dana atau rencana untuk setoran ini.")
    elif data.fund_key is not None or data.life_plan_id is not None:
        raise InvalidInputError("Pos Dana dan rencana hanya diisi untuk setoran.")

    transaction = Transaction(
        account_id=data.account_id,
        date=data.date,
        type=data.type,
        amount=_signed(data.type, data.amount, incoming=data.direction == "in"),
        description=data.description,
        category_id=data.category_id,
        scope=data.scope,
        scope_set_by_user=True,
        is_emergency=data.is_emergency,
        categorized_by=CategorizedBy.USER if data.category_id is not None else None,
        confidence=1.0 if data.category_id is not None else None,
        life_plan_id=plan.id if plan is not None else None,
        # Two equal records made by hand are both real, so each gets its own hash.
        dedup_hash=hashlib.sha256(f"manual|{uuid.uuid4().hex}".encode()).hexdigest(),
    )
    session.add(transaction)
    session.flush()
    if data.category_id is None:
        # Before the ledger: the category decides which Pos Dana an expense draws from.
        categorize_one(session, transaction, ai)
    ledger.refresh_transaction(session, transaction, timeline=timeline, setoran_fund_key=fund_key)
    if data.allocations is not None:
        ledger.apply_override(
            session,
            transaction,
            [(share.fund_key, share.amount) for share in data.allocations],
            timeline=timeline,
        )
    if plan is not None:
        adjust_plan(session, plan.id, data.amount)
    checkins.mark_recorded(session, today)
    session.commit()
    return transaction


def delete_transaction(session: Session, transaction_id: int) -> None:
    """Remove a transaction with its allocations. A plan loses the deposit again."""
    transaction = get_transaction(session, transaction_id)
    if transaction.type == TransactionType.SETORAN:
        adjust_plan(session, transaction.life_plan_id, -abs(transaction.amount))
    for row in ledger.allocation_rows(session, transaction.id):
        session.delete(row)
    session.flush()
    session.delete(transaction)
    session.commit()


def _apply_money_fields(
    session: Session, transaction: Transaction, changes: dict[str, Any], today: date
) -> str | None:
    """Apply date, type, amount, note, and fund edits. Returns the fund key of a deposit."""
    for name in ("date", "type", "amount", "description"):
        if name in changes and changes[name] is None:
            raise InvalidInputError("Tanggal, jenis, jumlah, dan catatan tidak boleh dikosongkan.")
    # Only a date that really changes is checked: an old row can still be edited.
    if "date" in changes and changes["date"] != transaction.date:
        check_not_far_ahead(changes["date"], today)
    old_type, old_amount = transaction.type, transaction.amount
    old_plan = transaction.life_plan_id if old_type == TransactionType.SETORAN else None
    if "description" in changes:
        transaction.description = changes["description"]
    if "date" in changes:
        transaction.date = changes["date"]
    new_type: TransactionType = changes.get("type", old_type)
    magnitude: int = changes.get("amount", abs(old_amount))
    transaction.type = new_type
    # A transfer keeps the direction the money had before the edit.
    transaction.amount = _signed(new_type, magnitude, incoming=old_amount > 0)

    fund_key: str | None = changes.get("fund_key")
    if fund_key is not None and new_type != TransactionType.SETORAN:
        raise InvalidInputError("Pos Dana hanya bisa dipilih untuk setoran.")
    if new_type == TransactionType.SETORAN:
        if fund_key is not None and old_plan is not None:
            raise InvalidInputError(MSG_PLAN_FUND)
        if fund_key is not None:
            _check_fund_on_date(load_timeline(session), transaction.date, fund_key)
        elif old_type != TransactionType.SETORAN:
            raise InvalidInputError("Pilih Pos Dana untuk setoran ini.")
        adjust_plan(session, old_plan, abs(transaction.amount) - abs(old_amount))
    else:
        # The row is no longer a deposit: the plan gives the money back.
        adjust_plan(session, old_plan, -abs(old_amount))
        transaction.life_plan_id = None

    if new_type != old_type and transaction.category_id is not None:
        category = session.get(Category, transaction.category_id)
        if category is None or category.kind not in _KINDS_FOR_TYPE[new_type]:
            # The old category does not fit the new type: back to "not categorized yet".
            transaction.category_id = None
            transaction.categorized_by = None
            transaction.confidence = None
    return fund_key


def update_transaction(
    session: Session, transaction_id: int, data: TransactionUpdate, *, today: date | None = None
) -> tuple[Transaction, RuleSuggestion | None]:
    """Apply an edit. A new category comes back with a rule to offer the user.

    Changing the amount, date, type, or category also brings the allocations and the
    fund of the row up to date. A hand-made income split is kept when it still totals
    the income and its funds still exist on the new date; otherwise the automatic split
    takes over.
    """
    transaction = get_transaction(session, transaction_id)
    changes = data.model_dump(exclude_unset=True)
    suggestion: RuleSuggestion | None = None
    old_type, old_category = transaction.type, transaction.category_id
    money_fields = {"date", "type", "amount", "description", "fund_key"} & changes.keys()
    setoran_fund_key = (
        _apply_money_fields(session, transaction, changes, today or checkins.current_day())
        if money_fields
        else None
    )

    if "scope" in changes:
        if changes["scope"] is None:
            raise InvalidInputError("Pilih pribadi, keluarga, atau bisnis.")
        transaction.scope = changes["scope"]
        # From here on rules and AI leave the scope of this row alone.
        transaction.scope_set_by_user = True
    if "is_emergency" in changes:
        if changes["is_emergency"] is None:
            raise InvalidInputError("Tanda darurat harus ya atau tidak.")
        transaction.is_emergency = changes["is_emergency"]
    if "category_id" in changes:
        category_id: int | None = changes["category_id"]
        if category_id is None:
            # Back to "not categorized yet": the next categorization run picks it up.
            transaction.category_id = None
            transaction.categorized_by = None
            transaction.confidence = None
        else:
            _check_category(session, category_id, transaction.type)
            changed = transaction.category_id != category_id
            transaction.category_id = category_id
            transaction.categorized_by = CategorizedBy.USER
            transaction.confidence = 1.0
            if changed:
                session.flush()
                suggestion = _suggest_rule(session, transaction)
    if money_fields - {"description"} or "category_id" in changes:
        ledger.refresh_transaction(
            session,
            transaction,
            setoran_fund_key=setoran_fund_key,
            keep_override=True,
            # Only the amount or the date changed: an expense keeps the Pos Dana it has.
            keep_fund=transaction.type == old_type and transaction.category_id == old_category,
        )
    session.commit()
    return transaction, suggestion
