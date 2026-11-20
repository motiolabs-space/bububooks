"""Account CRUD."""

from collections.abc import Sequence

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from bububook.models import Account, ImportFile, Transaction
from bububook.schemas.accounts import AccountCreate, AccountUpdate
from bububook.services.errors import ConflictError, NotFoundError
from bububook.services.imports import forget_account


def list_accounts(session: Session) -> Sequence[Account]:
    return session.scalars(select(Account).order_by(Account.id)).all()


def get_account(session: Session, account_id: int) -> Account:
    account = session.get(Account, account_id)
    if account is None:
        raise NotFoundError("Akun tidak ditemukan.")
    return account


def create_account(session: Session, data: AccountCreate) -> Account:
    account = Account(**data.model_dump())
    session.add(account)
    session.commit()
    return account


def update_account(session: Session, account_id: int, data: AccountUpdate) -> Account:
    account = get_account(session, account_id)
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(account, name, value)
    session.commit()
    return account


def delete_account(session: Session, account_id: int) -> None:
    account = get_account(session, account_id)
    used = session.scalar(
        select(func.count()).select_from(Transaction).where(Transaction.account_id == account_id)
    )
    if used:
        raise ConflictError("Akun ini masih punya transaksi, jadi belum bisa dihapus.")
    # Import history that added nothing for this account (all duplicates, or still
    # waiting) only loses its link; the history itself stays.
    session.execute(
        update(ImportFile).where(ImportFile.account_id == account_id).values(account_id=None)
    )
    # A remembered column mapping must not hand its files to whichever account gets
    # this id next.
    forget_account(session, account_id)
    session.delete(account)
    session.commit()
