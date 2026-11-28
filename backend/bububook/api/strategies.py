"""Allocation strategy, Pos Dana month view, and allocation ledger endpoints."""

import datetime as dt

from fastapi import APIRouter, Response, status
from sqlalchemy.orm import Session

from bububook.api.deps import MonthQuery, SessionDep, TodayDep
from bububook.models import AllocationStrategy
from bububook.schemas.strategies import (
    AllocationLedgerRead,
    AllocationShare,
    FundMonthRead,
    FundSummaryRead,
    IncomeAllocationRead,
    ScheduledStrategyRead,
    StrategyBrief,
    StrategyCreate,
    StrategyRead,
    StrategyReset,
    StrategyTemplateRead,
    TemplateFundRead,
)
from bububook.services import funds as fund_service
from bububook.services import strategies as service
from bububook.services import strategy_changes
from bububook.services.errors import NotFoundError
from bububook.services.strategy_templates import DEFAULT_TEMPLATE_KEY, STRATEGY_TEMPLATES

router = APIRouter(tags=["strategies"])


def summary_read(summary: fund_service.FundSummary) -> FundSummaryRead:
    return FundSummaryRead(
        month=summary.month,
        strategy=StrategyBrief.model_validate(summary.strategy) if summary.strategy else None,
        funds=[FundMonthRead.model_validate(fund, from_attributes=True) for fund in summary.funds],
        total_allocated=summary.total_allocated,
        total_used=summary.total_used,
    )


@router.get("/strategies", response_model=list[StrategyRead])
def list_strategies(session: SessionDep) -> list[StrategyRead]:
    """Every saved version, newest first. Earlier months keep their own version."""
    first = service.first_version_id(session)
    result = [StrategyRead.model_validate(item) for item in service.list_strategies(session)]
    for read in result:
        read.since_start = read.id == first
    return result


def _with_scheduled(session: Session, strategy: AllocationStrategy, today: dt.date) -> StrategyRead:
    read = StrategyRead.model_validate(strategy)
    read.since_start = strategy.id == service.first_version_id(session)
    scheduled = strategy_changes.scheduled_strategy(session, today=today)
    if scheduled is not None:
        read.scheduled = ScheduledStrategyRead.model_validate(scheduled)
    return read


@router.get("/strategies/active", response_model=StrategyRead)
def active_strategy(session: SessionDep, today: TodayDep) -> StrategyRead:
    """The strategy in force today. `scheduled` is the change that waits, if any."""
    strategy = service.get_active_strategy(session)
    if strategy is None:
        raise NotFoundError("Belum ada strategi alokasi.")
    return _with_scheduled(session, strategy, today)


@router.post("/strategies", response_model=StrategyRead, status_code=status.HTTP_201_CREATED)
def save_strategy(data: StrategyCreate, session: SessionDep, today: TodayDep) -> StrategyRead:
    """Save a new version. Refused unless there are 2 to 8 Pos Dana totalling exactly 100%.

    The version applies from `effective_from` (first day of a month, default the current
    month, never before the previous version). Earlier months are not changed.

    A coming month schedules the change: the answer is the strategy that stays in force,
    with the change in `scheduled`. It becomes a version when its month comes. Any save
    or reset replaces a change that was scheduled before.
    """
    strategy = strategy_changes.save_strategy(session, data, today=today)
    return _with_scheduled(session, strategy, today)


@router.post("/strategies/reset", response_model=StrategyRead, status_code=status.HTTP_201_CREATED)
def reset_strategy(
    session: SessionDep, today: TodayDep, data: StrategyReset | None = None
) -> StrategyRead:
    """`Kembalikan ke 3 Warna Uang`: a new version with the original template values."""
    strategy = strategy_changes.reset_strategy(
        session, today=today, effective_from=data.effective_from if data else None
    )
    return _with_scheduled(session, strategy, today)


@router.delete("/strategies/scheduled", status_code=status.HTTP_204_NO_CONTENT)
def cancel_scheduled_strategy(session: SessionDep) -> Response:
    """Forget the scheduled change. Nothing else changes; safe to repeat."""
    strategy_changes.cancel_scheduled(session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/strategy-templates", response_model=list[StrategyTemplateRead])
def strategy_templates() -> list[StrategyTemplateRead]:
    """The ready templates of PRD F2. A custom ("Bebas") strategy has no template."""
    return [
        StrategyTemplateRead(
            key=template.key,
            name=template.name,
            is_default=template.key == DEFAULT_TEMPLATE_KEY,
            funds=[
                TemplateFundRead.model_validate(fund, from_attributes=True)
                for fund in template.funds
            ],
        )
        for template in STRATEGY_TEMPLATES.values()
    ]


@router.get("/funds/summary", response_model=FundSummaryRead)
def funds_summary(
    session: SessionDep, today: TodayDep, month: MonthQuery | None = None
) -> FundSummaryRead:
    """Per Pos Dana: allocated, used, remaining, and percent used, with carry over."""
    return summary_read(fund_service.fund_summary(session, month or f"{today:%Y-%m}"))


@router.get("/allocations", response_model=AllocationLedgerRead)
def allocation_ledger(
    session: SessionDep, today: TodayDep, month: MonthQuery | None = None
) -> AllocationLedgerRead:
    """Each income of the month with its split, and each Pos Dana with its balance."""
    month = month or f"{today:%Y-%m}"
    summary = summary_read(fund_service.fund_summary(session, month))
    return AllocationLedgerRead(
        month=month,
        strategy=summary.strategy,
        incomes=[
            IncomeAllocationRead(
                transaction_id=income.transaction_id,
                date=income.date,
                description=income.description,
                amount=income.amount,
                is_override=income.is_override,
                allocations=[
                    AllocationShare.model_validate(share, from_attributes=True)
                    for share in income.allocations
                ],
            )
            for income in fund_service.ledger_incomes(session, month)
        ],
        funds=summary.funds,
    )


@router.get("/allocations/export")
def export_allocations(session: SessionDep, month: MonthQuery | None = None) -> Response:
    """The allocation ledger as a CSV file. Without `month`: every month."""
    text = fund_service.ledger_csv(session, month)
    name = f"bububook-alokasi-{month}.csv" if month else "bububook-alokasi.csv"
    return Response(
        # The byte order mark makes spreadsheet programs read the file as UTF-8.
        content=("﻿" + text).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
