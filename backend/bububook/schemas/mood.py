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
    # The clip that goes with `asset_url` (same slot), when the pack has one.
    animation_url: str | None = None
    # The art has a transparent background: do not blend it into the card.
    transparent: bool = False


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


class MascotSlotRead(BaseModel):
    key: str
    # The slot that stands in when the pack brings nothing for this one.
    fallback: str | None
    # Whether the app plays an animation in this place.
    animated: bool
    # The pack declares a picture / an animation for this very key.
    has_image: bool
    has_animation: bool
    # The key whose picture is shown here (the slot itself, or one of its fallbacks).
    source: str


class MascotPackRead(BaseModel):
    id: str
    name: str
    author: str
    description: str
    version: str
    active: bool
    # The art has a transparent background: do not blend it into the card.
    transparent: bool
    # Slot key -> picture URL. Every slot of the catalog is there: one that the pack
    # does not bring points to the picture of its fallback.
    assets: dict[str, str]
    # Slot key -> clip URL, only for the slots that show an animation.
    animations: dict[str, str]
    # The keys the pack really brings a picture for.
    declared: list[str]
    # The catalog of slots, in display order, with what this pack has for each.
    slots: list[MascotSlotRead]


class MascotList(BaseModel):
    active: str | None
    packs: list[MascotPackRead]
