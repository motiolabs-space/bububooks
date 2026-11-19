"""Accounts endpoints."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from bububook.api.deps import PathId
from bububook.core.db import get_session
from bububook.models import Account
from bububook.schemas.accounts import AccountCreate, AccountRead, AccountUpdate
from bububook.services import accounts as service

router = APIRouter(prefix="/accounts", tags=["accounts"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.get("", response_model=list[AccountRead])
def list_accounts(session: SessionDep) -> Sequence[Account]:
    return service.list_accounts(session)


@router.post("", response_model=AccountRead, status_code=status.HTTP_201_CREATED)
def create_account(data: AccountCreate, session: SessionDep) -> Account:
    return service.create_account(session, data)


@router.get("/{account_id}", response_model=AccountRead)
def get_account(account_id: PathId, session: SessionDep) -> Account:
    return service.get_account(session, account_id)


@router.patch("/{account_id}", response_model=AccountRead)
def update_account(account_id: PathId, data: AccountUpdate, session: SessionDep) -> Account:
    return service.update_account(session, account_id, data)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: PathId, session: SessionDep) -> Response:
    service.delete_account(session, account_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
