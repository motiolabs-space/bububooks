"""Dashboard, settings, and Tips Keuangan endpoints."""

from fastapi import APIRouter, Request

from bububook.api.deps import MonthQuery, SessionDep, TodayDep
from bububook.api.mood import mood_read
from bububook.api.plans import plan_read, reminder_read
from bububook.api.strategies import summary_read
from bububook.core.settings import Settings
from bububook.schemas.plans import FundWarningRead
from bububook.schemas.settings import (
    AISettingsRead,
    DashboardRead,
    DashboardReminders,
    MonthTotalsRead,
    MoodThresholds,
    SettingsRead,
    SettingsUpdate,
    TipLinkRead,
)
from bububook.services import app_settings, tips
from bububook.services import mood as mood_service
from bububook.services.dashboard import build_dashboard

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardRead)
def dashboard(
    session: SessionDep, today: TodayDep, request: Request, month: MonthQuery | None = None
) -> DashboardRead:
    """Month summary, Pos Dana progress, plans, due reminders, and Bubu in one call.

    `mood` is always about today, whichever month is shown.
    """
    settings: Settings = request.app.state.settings
    data = build_dashboard(session, today=today, month=month)
    # The fund figures of the current month are reused; another month is read again.
    mood = mood_service.read_mood(
        session, today=today, mascots_dir=settings.mascots_dir, summary=data.funds
    )
    return DashboardRead(
        month=data.month,
        today=data.today,
        totals=MonthTotalsRead.model_validate(data.totals, from_attributes=True),
        funds=summary_read(data.funds),
        plans=[plan_read(view) for view in data.plans],
        fund_warnings=[
            FundWarningRead.model_validate(warning, from_attributes=True)
            for warning in data.fund_warnings
        ],
        reminders=DashboardReminders(due=[reminder_read(view) for view in data.reminders]),
        mood=mood_read(mood),
    )


def _settings_read(user: app_settings.UserSettings, settings: Settings) -> SettingsRead:
    return SettingsRead(
        mood=MoodThresholds(
            sedih_days=user.sedih_days,
            marah_days=user.marah_days,
            disiplin_sedih=user.disiplin_sedih,
            disiplin_marah=user.disiplin_marah,
        ),
        mascot_pack=user.mascot_pack,
        ai=AISettingsRead(
            provider=settings.ai_provider,
            model=settings.ai_model,
            enabled=app_settings.ai_is_ready(settings),
        ),
        data_dir=str(settings.data_dir),
        statements_dir=str(settings.statements_dir),
        port=settings.port,
    )


@router.get("/settings", response_model=SettingsRead)
def get_settings(session: SessionDep, request: Request) -> SettingsRead:
    """Mood thresholds and mascot pack, plus the read-only start configuration."""
    return _settings_read(app_settings.read_settings(session), request.app.state.settings)


@router.put("/settings", response_model=SettingsRead)
def put_settings(data: SettingsUpdate, session: SessionDep, request: Request) -> SettingsRead:
    """Change mood thresholds or the mascot pack. Fields left out keep their value."""
    settings: Settings = request.app.state.settings
    user = app_settings.write_settings(session, data, mascots_dir=settings.mascots_dir)
    return _settings_read(user, settings)


@router.get("/tips/links", response_model=list[TipLinkRead])
def tips_links(request: Request) -> list[TipLinkRead]:
    """Channel shortcuts from `content/links.json`. Entries without a URL are hidden.

    The server only reads the local file; it never contacts the platforms.
    """
    settings: Settings = request.app.state.settings
    return [
        TipLinkRead.model_validate(link, from_attributes=True)
        for link in tips.load_links(settings.content_dir)
    ]
