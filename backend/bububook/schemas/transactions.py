"""Schemas for transactions."""

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from bububook.models.enums import CategorizedBy, Scope, TransactionType
from bububook.schemas.imports import DbId
from bububook.schemas.strategies import AllocationShareInput, FundKey, PositiveRupiah

Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
EARLIEST_DATE = dt.date(1970, 1, 1)
LATEST_DATE = dt.date(2999, 12, 31)


def check_date(value: dt.date | None) -> dt.date | None:
    if value is not None and not EARLIEST_DATE <= value <= LATEST_DATE:
        raise ValueError("tanggal di luar rentang yang didukung")
    return value


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int | None
    import_file_id: int | None
    date: dt.date
    type: TransactionType
    # Signed integer rupiah: negative is money out.
    amount: int
    description: str
    merchant: str | None
    category_id: int | None
    scope: Scope
    is_emergency: bool
    # Empty when no rule or AI matched and the row sits in the fallback category.
    categorized_by: CategorizedBy | None
    confidence: float | None
    # The Pos Dana an expense or deposit draws from (a fund of the strategy version
    # that covers the date). Null for income and transfers.
    fund_id: int | None
    life_plan_id: int | None
    created_at: dt.datetime
    updated_at: dt.datetime


class TransactionPage(BaseModel):
    items: list[TransactionRead]
    total: int
    limit: int
    offset: int


class TransactionCreate(BaseModel):
    """A record made by hand. `amount` is positive; the type decides the sign."""

    model_config = ConfigDict(extra="forbid")

    date: dt.date
    type: TransactionType
    amount: PositiveRupiah
    description: Description = ""
    category_id: DbId | None = None
    scope: Scope = Scope.PRIBADI
    is_emergency: bool = False
    account_id: DbId | None = None
    # `setoran` only: the Pos Dana the money is taken from, or the plan it goes to
    # (a plan brings its own Pos Dana).
    fund_key: FundKey | None = None
    life_plan_id: DbId | None = None
    # `transfer` only: money coming in or going out of the account. Default: out.
    direction: Literal["in", "out"] | None = None
    # `pemasukan` only: a hand-made split instead of the automatic one.
    allocations: Annotated[list[AllocationShareInput], Field(min_length=1, max_length=8)] | None = (
        None
    )

    _check_date = field_validator("date")(check_date)


class TransactionUpdate(BaseModel):
    """Partial update: the inline edits of the transaction table, and corrections."""

    model_config = ConfigDict(extra="forbid")

    # null takes the category away and hands the row back to automatic categorization.
    category_id: DbId | None = None
    scope: Scope | None = None
    is_emergency: bool | None = None
    date: dt.date | None = None
    type: TransactionType | None = None
    # Positive; the type decides the sign.
    amount: PositiveRupiah | None = None
    description: Description | None = None
    # `setoran` only: move the deposit to another Pos Dana.
    fund_key: FundKey | None = None

    _check_date = field_validator("date")(check_date)


class RuleSuggestion(BaseModel):
    """Offered after a correction: send it to `POST /api/rules` to make it a rule."""

    pattern: str
    category_id: int
    scope: Scope | None = None


class TransactionUpdated(TransactionRead):
    rule_suggestion: RuleSuggestion | None = None
