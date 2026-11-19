"""Schemas for Bubu's mood, check-ins, and mascot packs."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from bububook.models.enums import CheckinKind, Mood


class ReasonRead(BaseModel):
    # Stable code for the frontend (icon, link); `text` is what Bubu says.
    code: str
    # positive | neutral | warning | support
    tone: str
    text: str


class MoodMascotRead(BaseModel):
    pack: str
    name: str
    # The picture that fits right now (may be `peduli` or `waspada`).
    asset_url: str
    # The picture of the mood itself.
    mood_asset_url: str
    avatar_url: str


class CelebrationRead(BaseModel):
    plan_id: int
    plan_name: str
    percent: int
    text: str


class MoodRead(BaseModel):
    date: dt.date
    mood: Mood
    kenyang: int
    disiplin: int
    streak: int
    days_without_record: int
    # True after a record, an import, or a `no_transaction_today` check-in today.
    recorded_today: bool
    checkin: CheckinKind | None
    expression: str
    message: str
    # At most three, the most important first.
    reasons: list[ReasonRead]
    # Bubu's supportive line when the month has a Darurat transaction.
    support: str | None
    mascot: MoodMascotRead | None
    # Plan milestones (25, 50, 75, 100 percent) that were not shown yet. Mark one as
    # shown with `POST /api/mood/celebrations/seen`.
    celebrations: list[CelebrationRead]


class CheckinCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: CheckinKind = CheckinKind.NO_TRANSACTION_TODAY


class CheckinRead(BaseModel):
    date: dt.date
    kind: CheckinKind


class CheckinResult(BaseModel):
    checkin: CheckinRead
    mood: MoodRead


class CelebrationSeen(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: int = Field(strict=True, ge=1, le=2_147_483_647)
    percent: Literal[25, 50, 75, 100]


class CelebrationSeenResult(BaseModel):
    plan_id: int
    seen_percent: int


class MascotPackRead(BaseModel):
    id: str
    name: str
    author: str
    description: str
    version: str
    active: bool
    # Asset key -> URL. The three moods are always there; `peduli`, `waspada`,
    # `santai`, `hero`, and `avatar` point to a mood picture when the pack has none.
    assets: dict[str, str]
    # The asset keys the pack really brings.
    declared: list[str]


class MascotList(BaseModel):
    active: str | None
    packs: list[MascotPackRead]
