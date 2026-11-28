"""Transactions endpoints: list, record by hand, edit, delete, and the income split."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from bububook.api.deps import PathId, TodayDep
from bububook.core.db import get_session
from bububook.models import Transaction
from bububook.models.enums import Scope
from bububook.schemas.imports import DbId
from bububook.schemas.strategies import (
    AllocationOverride,
    AllocationShare,
    IncomeAllocationRead,
)
from bububook.schemas.transactions import (
    TransactionCreate,
    TransactionPage,
    TransactionRead,
    TransactionUpdate,
    TransactionUpdated,
)
from bububook.services import ledger
from bububook.services import transactions as service
from bububook.services.strategies import load_timeline, ordered_funds

router = APIRouter(prefix="/transactions", tags=["transactions"])

SessionDep = Annotated[Session, Depends(get_session)]
TransactionId = PathId


@router.get("", response_model=TransactionPage)
def list_transactions(
    session: SessionDep,
    month: Annotated[str | None, Query(max_length=7)] = None,
    account: DbId | None = None,
    category: DbId | None = None,
    scope: Scope | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=service.MAX_PAGE)] = 100,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
) -> TransactionPage:
    """Newest first. `category` also matches the subcategories of a parent category."""
    filters = service.TransactionFilters(
        month=month, account_id=account, category_id=category, scope=scope, search=search
    )
    rows, total = service.list_transactions(session, filters, limit=limit, offset=offset)
    return TransactionPage(
        items=[TransactionRead.model_validate(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{transaction_id}", response_model=TransactionRead)
def get_transaction(transaction_id: TransactionId, session: SessionDep) -> TransactionRead:
    return TransactionRead.model_validate(service.get_transaction(session, transaction_id))


@router.patch("/{transaction_id}", response_model=TransactionUpdated)
def update_transaction(
    transaction_id: TransactionId, data: TransactionUpdate, session: SessionDep, today: TodayDep
) -> TransactionUpdated:
    """Change category, scope, or the emergency flag.

    A new category marks the row as categorized by the user and comes back with
    `rule_suggestion`: post it to `/api/rules` when the user accepts the offer.
    """
    transaction, suggestion = service.update_transaction(session, transaction_id, data, today=today)
    result = TransactionUpdated.model_validate(transaction)
    result.rule_suggestion = suggestion
    return result


@router.post("", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
def create_transaction(
    data: TransactionCreate, request: Request, session: SessionDep, today: TodayDep
) -> TransactionRead:
    """Record a transaction by hand. `amount` is positive; the type decides the sign.

    A `pemasukan` is split into the Pos Dana of the strategy that covers its date
    (send `allocations` for a hand-made split). A `pengeluaran` draws from the Pos Dana
    of its category, a `setoran` from `fund_key` or from the Pos Dana of `life_plan_id`.
    A `pemasukan` or `pengeluaran` without `category_id` is categorized before the answer
    (rules, keywords, AI when configured, then the fallback category).
    """
    ai = getattr(request.app.state, "ai", None)
    return TransactionRead.model_validate(
        service.create_transaction(session, data, today=today, ai=ai)
    )


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(transaction_id: TransactionId, session: SessionDep) -> Response:
    """Delete a transaction together with its allocations."""
    service.delete_transaction(session, transaction_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _allocation_read(session: Session, transaction: Transaction) -> IncomeAllocationRead:
    rows = ledger.allocation_rows(session, transaction.id)
    strategy = load_timeline(session).at(transaction.date)
    funds = ordered_funds(strategy) if strategy is not None else []
    names = {fund.key: fund.name for fund in funds}
    order = {fund.key: position for position, fund in enumerate(funds)}
    return IncomeAllocationRead(
        transaction_id=transaction.id,
        date=transaction.date,
        description=transaction.description,
        amount=transaction.amount,
        is_override=any(row.is_override for row in rows),
        allocations=[
            AllocationShare(
                fund_key=row.fund_key,
                fund_name=names.get(row.fund_key, row.fund_key),
                amount=row.amount,
            )
            for row in sorted(rows, key=lambda row: order.get(row.fund_key, 99))
        ],
    )


@router.get("/{transaction_id}/allocation", response_model=IncomeAllocationRead)
def get_allocation(transaction_id: TransactionId, session: SessionDep) -> IncomeAllocationRead:
    """How one income is split over the Pos Dana."""
    return _allocation_read(session, service.get_transaction(session, transaction_id))


@router.put("/{transaction_id}/allocation", response_model=IncomeAllocationRead)
def override_allocation(
    transaction_id: TransactionId, data: AllocationOverride, session: SessionDep
) -> IncomeAllocationRead:
    """Give one income its own split. The amounts must total the income exactly."""
    transaction = ledger.set_override(
        session,
        transaction_id,
        [(share.fund_key, share.amount) for share in data.allocations],
    )
    return _allocation_read(session, transaction)


@router.delete("/{transaction_id}/allocation", response_model=IncomeAllocationRead)
def reset_allocation(transaction_id: TransactionId, session: SessionDep) -> IncomeAllocationRead:
    """Drop the hand-made split and go back to the automatic one."""
    return _allocation_read(session, ledger.clear_override(session, transaction_id))
