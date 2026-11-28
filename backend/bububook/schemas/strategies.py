"""Schemas for allocation strategies, funds, and the allocation ledger."""

import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from bububook.schemas.categories import Color, Icon, Name

# A whole number only: 60.0 or "60" is refused, so no float ever reaches the money math.
BasisPoints = Annotated[int, Field(strict=True, ge=0, le=10_000)]
Rupiah = Annotated[int, Field(strict=True, ge=0, le=10**13)]
PositiveRupiah = Annotated[int, Field(strict=True, gt=0, le=10**13)]
FundKey = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[a-z0-9_]{1,40}$", max_length=40)
]


class FundRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    name: str
    # Basis points: 6000 is 60%.
    percent: int
    color: str | None
    icon: str | None
    sort_order: int
    carry_over: bool


class ScheduledFundRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    name: str
    percent: int
    color: str | None
    icon: str | None
    carry_over: bool


class ScheduledStrategyRead(BaseModel):
    """A change that waits for a coming month. It is not a version yet: it has no id."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    template_key: str | None
    # First day of the month it starts in; always after the current month.
    effective_from: dt.date
    is_modified: bool
    funds: list[ScheduledFundRead]


class StrategyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    template_key: str | None
    effective_from: dt.date
    is_active: bool
    # True when a template was changed: the UI labels it "Dimodifikasi".
    is_modified: bool
    funds: list[FundRead]
    # True for the first version of the book: it also covers every earlier date, so its
    # `effective_from` (the seed date) is not a month the user chose and is not shown.
    since_start: bool = False
    # Filled on the active strategy (and on the answer to a save) when a change waits.
    scheduled: ScheduledStrategyRead | None = None


class FundInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Keep the key of an existing fund to keep its history; leave it out for a new fund.
    # Without a key, a fund named like a current fund (any letter case) keeps that key.
    key: FundKey | None = None
    name: Name
    percent: BasisPoints
    color: Color | None = None
    icon: Icon | None = None
    # False means "reset monthly": the balance does not move to the next month.
    carry_over: bool = True


class StrategyCreate(BaseModel):
    """A new strategy version. Send `funds`, or only `template_key` to use a template as is.

    Without `template_key` the version stays on the template of the current strategy;
    `template_key: null` makes it a custom ("Bebas") strategy.
    """

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    template_key: Annotated[str, StringConstraints(max_length=40)] | None = None
    # First day of the month the version starts in. Default: the current month.
    # A coming month schedules the change: it replaces any change scheduled before.
    effective_from: dt.date | None = None
    # In display order. The first fund receives the rounding remainder.
    funds: Annotated[list[FundInput], Field(max_length=50)] | None = None
    # For funds that disappear: old fund key -> key of the fund that takes over its
    # categories, plans, and balance.
    category_fund_map: dict[str, str] | None = None


class StrategyReset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_from: dt.date | None = None


class TemplateFundRead(BaseModel):
    key: str
    name: str
    percent: int
    color: str
    icon: str


class StrategyTemplateRead(BaseModel):
    key: str
    name: str
    is_default: bool
    funds: list[TemplateFundRead]


class FundMonthRead(BaseModel):
    """One Pos Dana in one month. Amounts are integer rupiah."""

    key: str
    name: str
    color: str | None
    icon: str | None
    sort_order: int
    carry_over: bool
    # Planned share of income, and the share of this month's spending it really took.
    planned_percent: int
    actual_percent: int | None
    # Balance brought in from earlier months (0 when the fund resets monthly).
    carry_in: int
    allocated: int
    used: int
    # Part of `used` that is flagged Darurat.
    used_emergency: int
    remaining: int
    # `used` as basis points of carry_in + allocated; null when nothing was available.
    percent_used: int | None
    is_negative: bool


class StrategyBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    template_key: str | None
    effective_from: dt.date
    is_modified: bool


class FundSummaryRead(BaseModel):
    month: str
    strategy: StrategyBrief | None
    funds: list[FundMonthRead]
    total_allocated: int
    total_used: int


class AllocationShare(BaseModel):
    fund_key: str
    fund_name: str
    amount: int


class IncomeAllocationRead(BaseModel):
    transaction_id: int
    date: dt.date
    description: str
    amount: int
    is_override: bool
    allocations: list[AllocationShare]


class AllocationLedgerRead(BaseModel):
    month: str
    strategy: StrategyBrief | None
    incomes: list[IncomeAllocationRead]
    # Each fund with its opening balance (carry_in) and closing balance (remaining).
    funds: list[FundMonthRead]


class AllocationShareInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fund_key: FundKey
    amount: Rupiah


class AllocationOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Funds left out get Rp0. The amounts must total the income exactly.
    allocations: Annotated[list[AllocationShareInput], Field(min_length=1, max_length=8)]
