"""Transactions: the filtered list, and the inline edits (category, scope, emergency).

Recording by hand and deleting arrive with the allocation phase.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from bububook.models import Category, Transaction
from bububook.models.enums import CategorizedBy, CategoryKind, Scope, TransactionType
from bububook.schemas.transactions import RuleSuggestion, TransactionUpdate
from bububook.services.categorize import fold, load_catalog, suggest_rule_pattern
from bububook.services.errors import InvalidInputError, NotFoundError

_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
MAX_PAGE = 500

# Which kinds of category a transaction type may carry.
_KINDS_FOR_TYPE: dict[TransactionType, tuple[CategoryKind, ...]] = {
    TransactionType.PENGELUARAN: (CategoryKind.EXPENSE, CategoryKind.TRANSFER),
    TransactionType.PEMASUKAN: (CategoryKind.INCOME, CategoryKind.TRANSFER),
    TransactionType.SETORAN: (CategoryKind.EXPENSE, CategoryKind.TRANSFER),
    TransactionType.TRANSFER: (CategoryKind.TRANSFER,),
}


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


def update_transaction(
    session: Session, transaction_id: int, data: TransactionUpdate
) -> tuple[Transaction, RuleSuggestion | None]:
    """Apply an inline edit. A new category comes back with a rule to offer the user."""
    transaction = get_transaction(session, transaction_id)
    changes = data.model_dump(exclude_unset=True)
    suggestion: RuleSuggestion | None = None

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
            category = session.get(Category, category_id)
            if category is None:
                raise InvalidInputError("Kategori tidak ditemukan.")
            if category.kind not in _KINDS_FOR_TYPE[transaction.type]:
                raise InvalidInputError("Kategori ini tidak cocok dengan jenis transaksinya.")
            changed = transaction.category_id != category_id
            transaction.category_id = category_id
            transaction.categorized_by = CategorizedBy.USER
            transaction.confidence = 1.0
            if changed:
                session.flush()
                suggestion = _suggest_rule(session, transaction)
    session.commit()
    return transaction, suggestion
