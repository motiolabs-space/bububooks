"""Schemas for life plans (Rencana Keuangan) and income reminders."""

import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from bububook.models.enums import Cadence, LifePlanStatus, ReminderKind
from bububook.schemas.imports import DbId
from bububook.schemas.strategies import FundKey, PositiveRupiah, Rupiah
from bububook.schemas.transactions import Description, TransactionRead, check_date

PlanName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Priority = Annotated[int, Field(strict=True, ge=0, le=1000)]


class LifePlanCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: PlanName
    target_amount: PositiveRupiah
    target_date: dt.date
    # What is already set aside for this plan when it is created.
    saved_amount: Rupiah = 0
    # Lower comes first.
    priority: Priority = 0
    fund_key: FundKey

    _check_date = field_validator("target_date")(check_date)


class LifePlanUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: PlanName | None = None
    target_amount: PositiveRupiah | None = None
    target_date: dt.date | None = None
    saved_amount: Rupiah | None = None
    priority: Priority | None = None
    status: LifePlanStatus | None = None
    fund_key: FundKey | None = None

    _check_date = field_validator("target_date")(check_date)


class LifePlanRead(BaseModel):
    id: int
    name: str
    target_amount: int
    target_date: dt.date
    saved_amount: int
    priority: int
    status: LifePlanStatus
    fund_key: str
    remaining_amount: int
    # Rounded up; 0 when the target date is today or has passed.
    months_remaining: int
    # Whole rupiah, rounded up. Everything still missing when no month is left.
    required_monthly: int
    # Saved as basis points of the target, at most 10000.
    progress_bp: int
    # sesuai_rencana, tertinggal, or tercapai.
    badge: str
    is_overdue: bool
    created_at: dt.datetime
    updated_at: dt.datetime


class FundWarningRead(BaseModel):
    fund_key: str
    required_total: int
    # The planned share per month: `fund_percent` of `basis_income`, rounded down.
    # Not what the fund really received, so a hand-made split of one income cannot skew it.
    monthly_allocation: int
    # The month whose income the comparison uses (YYYY-MM).
    basis_month: str
    # Basis points of the fund in the strategy in force today.
    fund_percent: int
    # Total income of `basis_month`, whole rupiah.
    basis_income: int


class LifePlanList(BaseModel):
    items: list[LifePlanRead]
    fund_warnings: list[FundWarningRead]


class PlanMonthRead(BaseModel):
    month: str
    planned_cumulative: int
    contributed: int
    actual_cumulative: int | None
    # done, missed, pending (this month, nothing yet), or upcoming.
    state: str


class LifePlanDetail(LifePlanRead):
    months: list[PlanMonthRead]


class ContributionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount: PositiveRupiah
    # Default: today.
    date: dt.date | None = None
    description: Description | None = None
    account_id: DbId | None = None

    _check_date = field_validator("date")(check_date)


class ContributionRead(BaseModel):
    transaction: TransactionRead
    plan: LifePlanRead


# --- income reminders -----------------------------------------------------------------


class ReminderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: PlanName
    kind: ReminderKind = ReminderKind.MAIN
    cadence: Cadence
    expected_amount: Rupiah
    next_due: dt.date

    _check_date = field_validator("next_due")(check_date)


class ReminderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: PlanName | None = None
    kind: ReminderKind | None = None
    cadence: Cadence | None = None
    expected_amount: Rupiah | None = None
    next_due: dt.date | None = None

    _check_date = field_validator("next_due")(check_date)


class ReminderRead(BaseModel):
    id: int
    name: str
    kind: ReminderKind
    cadence: Cadence
    expected_amount: int
    next_due: dt.date
    # overdue, due (today), or upcoming.
    state: str
    days_overdue: int
    created_at: dt.datetime
    updated_at: dt.datetime
