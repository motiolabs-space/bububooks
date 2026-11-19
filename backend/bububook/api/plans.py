"""Life plan (Rencana Keuangan) and income reminder endpoints."""

import datetime as dt

from fastapi import APIRouter, Response, status

from bububook.api.deps import PathId, SessionDep, TodayDep
from bububook.models import LifePlan
from bububook.schemas.plans import (
    ContributionCreate,
    ContributionRead,
    FundWarningRead,
    LifePlanCreate,
    LifePlanDetail,
    LifePlanList,
    LifePlanRead,
    LifePlanUpdate,
    PlanMonthRead,
    ReminderCreate,
    ReminderRead,
    ReminderUpdate,
)
from bububook.schemas.transactions import TransactionRead
from bububook.services import plans as service
from bububook.services import reminders as reminder_service

router = APIRouter(tags=["plans"])


def plan_read(view: service.PlanView) -> LifePlanRead:
    plan = view.plan
    return LifePlanRead(
        id=plan.id,
        name=plan.name,
        target_amount=plan.target_amount,
        target_date=plan.target_date,
        saved_amount=plan.saved_amount,
        priority=plan.priority,
        status=plan.status,
        fund_key=plan.fund_key,
        remaining_amount=view.remaining_amount,
        months_remaining=view.months_remaining,
        required_monthly=view.required_monthly,
        progress_bp=view.progress_bp,
        badge=view.badge.value,
        is_overdue=view.is_overdue,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


def reminder_read(view: reminder_service.ReminderView) -> ReminderRead:
    reminder = view.reminder
    return ReminderRead(
        id=reminder.id,
        name=reminder.name,
        kind=reminder.kind,
        cadence=reminder.cadence,
        expected_amount=reminder.expected_amount,
        next_due=reminder.next_due,
        state=view.state.value,
        days_overdue=view.days_overdue,
        created_at=reminder.created_at,
        updated_at=reminder.updated_at,
    )


def _plan(plan: LifePlan, today: dt.date) -> LifePlanRead:
    return plan_read(service.view_of(plan, today))


@router.get("/life-plans", response_model=LifePlanList)
def list_plans(session: SessionDep, today: TodayDep) -> LifePlanList:
    """Every plan with its required monthly saving, and the Pos Dana that are overbooked."""
    views = [service.view_of(plan, today) for plan in service.list_plans(session)]
    return LifePlanList(
        items=[plan_read(view) for view in views],
        fund_warnings=[
            FundWarningRead.model_validate(warning, from_attributes=True)
            for warning in service.fund_warnings(session, views, today)
        ],
    )


@router.post("/life-plans", response_model=LifePlanRead, status_code=status.HTTP_201_CREATED)
def create_plan(data: LifePlanCreate, session: SessionDep, today: TodayDep) -> LifePlanRead:
    return _plan(service.create_plan(session, data), today)


@router.get("/life-plans/{plan_id}", response_model=LifePlanDetail)
def get_plan(plan_id: PathId, session: SessionDep, today: TodayDep) -> LifePlanDetail:
    """Plan detail: planned against actual per month, and the contribution checklist."""
    plan = service.get_plan(session, plan_id)
    return LifePlanDetail(
        **_plan(plan, today).model_dump(),
        months=[
            PlanMonthRead(
                month=month.month,
                planned_cumulative=month.planned_cumulative,
                contributed=month.contributed,
                actual_cumulative=month.actual_cumulative,
                state=month.state.value,
            )
            for month in service.plan_months(session, plan, today)
        ],
    )


@router.patch("/life-plans/{plan_id}", response_model=LifePlanRead)
def update_plan(
    plan_id: PathId, data: LifePlanUpdate, session: SessionDep, today: TodayDep
) -> LifePlanRead:
    return _plan(service.update_plan(session, plan_id, data), today)


@router.post(
    "/life-plans/{plan_id}/contributions",
    response_model=ContributionRead,
    status_code=status.HTTP_201_CREATED,
)
def contribute(
    plan_id: PathId, data: ContributionCreate, session: SessionDep, today: TodayDep
) -> ContributionRead:
    """`Setor ke rencana ini`: records a `setoran` taken from the Pos Dana of the plan."""
    transaction = service.contribute(session, plan_id, data, today=today)
    return ContributionRead(
        transaction=TransactionRead.model_validate(transaction),
        plan=_plan(service.get_plan(session, plan_id), today),
    )


# --- income reminders -----------------------------------------------------------------


@router.get("/income-reminders", response_model=list[ReminderRead])
def list_reminders(session: SessionDep, today: TodayDep) -> list[ReminderRead]:
    return [
        reminder_read(reminder_service.view_of(reminder, today))
        for reminder in reminder_service.list_reminders(session)
    ]


@router.post("/income-reminders", response_model=ReminderRead, status_code=status.HTTP_201_CREATED)
def create_reminder(data: ReminderCreate, session: SessionDep, today: TodayDep) -> ReminderRead:
    reminder = reminder_service.create_reminder(session, data)
    return reminder_read(reminder_service.view_of(reminder, today))


@router.patch("/income-reminders/{reminder_id}", response_model=ReminderRead)
def update_reminder(
    reminder_id: PathId, data: ReminderUpdate, session: SessionDep, today: TodayDep
) -> ReminderRead:
    reminder = reminder_service.update_reminder(session, reminder_id, data)
    return reminder_read(reminder_service.view_of(reminder, today))


@router.post("/income-reminders/{reminder_id}/received", response_model=ReminderRead)
def reminder_received(reminder_id: PathId, session: SessionDep, today: TodayDep) -> ReminderRead:
    """The income came in: the reminder moves to its next date."""
    reminder = reminder_service.mark_received(session, reminder_id, today=today)
    return reminder_read(reminder_service.view_of(reminder, today))


@router.delete("/income-reminders/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reminder(reminder_id: PathId, session: SessionDep) -> Response:
    reminder_service.delete_reminder(session, reminder_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
