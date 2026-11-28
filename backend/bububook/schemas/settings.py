"""Schemas for settings, the dashboard, and Tips Keuangan links."""

import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from bububook.schemas.mood import MoodRead
from bububook.schemas.plans import FundWarningRead, LifePlanRead, ReminderRead
from bububook.schemas.strategies import FundSummaryRead

Days = Annotated[int, Field(strict=True, ge=1, le=365)]
Meter = Annotated[int, Field(strict=True, ge=0, le=100)]
PackName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,39}$")]


class MoodThresholds(BaseModel):
    # Days without a record before Bubu is sedih, then marah.
    sedih_days: int
    marah_days: int
    # Disiplin below these values: sedih, then marah.
    disiplin_sedih: int
    disiplin_marah: int


class MoodThresholdsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sedih_days: Days | None = None
    marah_days: Days | None = None
    disiplin_sedih: Meter | None = None
    disiplin_marah: Meter | None = None


class AISettingsRead(BaseModel):
    """Set in `.env`, shown read-only. A key is never returned."""

    provider: str
    model: str
    enabled: bool


class SettingsRead(BaseModel):
    mood: MoodThresholds
    mascot_pack: str
    ai: AISettingsRead
    data_dir: str
    statements_dir: str
    port: int


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mood: MoodThresholdsUpdate | None = None
    mascot_pack: PackName | None = None


class TipLinkRead(BaseModel):
    platform: str
    label: str
    description: str
    url: str


class MonthTotalsRead(BaseModel):
    pemasukan: int
    pengeluaran: int
    setoran: int
    sisa: int
    transaction_count: int
    # The `pengeluaran` rows only (E2E round 2, C5).
    expense_count: int


class DashboardReminders(BaseModel):
    # Due today or overdue, oldest first.
    due: list[ReminderRead]


class DashboardRead(BaseModel):
    month: str
    today: dt.date
    totals: MonthTotalsRead
    funds: FundSummaryRead
    plans: list[LifePlanRead]
    fund_warnings: list[FundWarningRead]
    reminders: DashboardReminders
    # Bubu's mood, meters, streak, and reasons, as of today.
    mood: MoodRead
