"""Schemas for transactions."""

import datetime as dt

from pydantic import BaseModel, ConfigDict

from bububook.models.enums import CategorizedBy, Scope, TransactionType
from bububook.schemas.imports import DbId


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
    fund_id: int | None
    life_plan_id: int | None
    created_at: dt.datetime
    updated_at: dt.datetime


class TransactionPage(BaseModel):
    items: list[TransactionRead]
    total: int
    limit: int
    offset: int


class TransactionUpdate(BaseModel):
    """Partial update: the inline edits of the transaction table."""

    model_config = ConfigDict(extra="forbid")

    # null takes the category away and hands the row back to automatic categorization.
    category_id: DbId | None = None
    scope: Scope | None = None
    is_emergency: bool | None = None


class RuleSuggestion(BaseModel):
    """Offered after a correction: send it to `POST /api/rules` to make it a rule."""

    pattern: str
    category_id: int
    scope: Scope | None = None


class TransactionUpdated(TransactionRead):
    rule_suggestion: RuleSuggestion | None = None
