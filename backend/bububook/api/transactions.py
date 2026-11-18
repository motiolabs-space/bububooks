"""Transactions endpoints: the filtered list and the inline edits."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from bububook.core.db import get_session
from bububook.models.enums import Scope
from bububook.schemas.imports import DbId
from bububook.schemas.transactions import (
    TransactionPage,
    TransactionRead,
    TransactionUpdate,
    TransactionUpdated,
)
from bububook.services import transactions as service

router = APIRouter(prefix="/transactions", tags=["transactions"])

SessionDep = Annotated[Session, Depends(get_session)]
TransactionId = Annotated[int, Path(ge=1, le=2_147_483_647)]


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
    transaction_id: TransactionId, data: TransactionUpdate, session: SessionDep
) -> TransactionUpdated:
    """Change category, scope, or the emergency flag.

    A new category marks the row as categorized by the user and comes back with
    `rule_suggestion`: post it to `/api/rules` when the user accepts the offer.
    """
    transaction, suggestion = service.update_transaction(session, transaction_id, data)
    result = TransactionUpdated.model_validate(transaction)
    result.rule_suggestion = suggestion
    return result
