"""Bubu's mood, daily check-ins, and mascot packs."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from bububook.api.deps import SessionDep, TodayDep
from bububook.core.settings import Settings
from bububook.schemas.mood import (
    CelebrationRead,
    CelebrationSeen,
    CelebrationSeenResult,
    CheckinCreate,
    CheckinRead,
    CheckinResult,
    MascotList,
    MascotPackRead,
    MascotSlotRead,
    MoodMascotRead,
    MoodRead,
    ReasonRead,
)
from bububook.services import app_settings, checkins, mascots
from bububook.services import mood as service

router = APIRouter(tags=["mood"])

# A community SVG is shown as a picture only: nothing in it may run or load.
SVG_POLICY = "default-src 'none'; style-src 'unsafe-inline'; sandbox"


def mood_read(view: service.MoodView) -> MoodRead:
    state = view.state
    return MoodRead(
        date=state.date,
        mood=state.mood,
        kenyang=state.kenyang,
        disiplin=state.disiplin,
        streak=state.streak,
        days_without_record=state.days_without_record,
        recorded_today=state.recorded_today,
        checkin=state.checkin,
        expression=state.expression,
        message=view.message,
        reasons=[ReasonRead(**reason) for reason in view.reasons],
        support=view.support,
        mascot=(
            MoodMascotRead.model_validate(view.mascot, from_attributes=True)
            if view.mascot is not None
            else None
        ),
        celebrations=[
            CelebrationRead.model_validate(item, from_attributes=True) for item in view.celebrations
        ],
    )


def _mascots_dir(request: Request) -> Path:
    settings: Settings = request.app.state.settings
    return settings.mascots_dir


@router.get("/mood", response_model=MoodRead)
def get_mood(session: SessionDep, today: TodayDep, request: Request) -> MoodRead:
    """Mood, Kenyang, Disiplin, streak, and the top reasons, as of today."""
    return mood_read(service.read_mood(session, today=today, mascots_dir=_mascots_dir(request)))


@router.post("/mood/celebrations/seen", response_model=CelebrationSeenResult)
def celebration_seen(data: CelebrationSeen, session: SessionDep) -> CelebrationSeenResult:
    """The frontend showed a milestone celebration; it will not come back."""
    seen = service.mark_milestone_seen(session, data.plan_id, data.percent)
    return CelebrationSeenResult(plan_id=data.plan_id, seen_percent=seen)


@router.post("/checkins", response_model=CheckinResult)
def check_in(
    session: SessionDep, today: TodayDep, request: Request, data: CheckinCreate | None = None
) -> CheckinResult:
    """`Tidak ada transaksi hari ini`: keeps the streak and feeds Bubu. Always for today.

    A day that already has a record stays `recorded`. Sending it twice changes nothing.
    """
    kind = (data or CheckinCreate()).kind
    row = checkins.check_in(session, today, kind)
    view = service.read_mood(session, today=today, mascots_dir=_mascots_dir(request))
    return CheckinResult(checkin=CheckinRead(date=row.date, kind=row.kind), mood=mood_read(view))


def _pack_read(pack: mascots.MascotPack, *, active: bool) -> MascotPackRead:
    return MascotPackRead(
        id=pack.id,
        name=pack.name,
        author=pack.author,
        description=pack.description,
        version=pack.version,
        active=active,
        transparent=pack.transparent,
        assets={
            key: mascots.asset_url(pack, file_name)
            for key, file_name in pack.resolved_assets().items()
        },
        animations={
            key: mascots.asset_url(pack, file_name)
            for key, file_name in pack.resolved_animations().items()
        },
        declared=sorted(pack.assets),
        slots=[
            MascotSlotRead(
                key=slot.key,
                fallback=slot.fallback,
                animated=slot.animated,
                has_image=slot.key in pack.assets,
                has_animation=slot.key in pack.animations,
                source=pack.resolve(slot.key).source,
            )
            for slot in mascots.SLOTS
        ],
    )


@router.get("/mascots", response_model=MascotList)
def list_mascots(session: SessionDep, request: Request) -> MascotList:
    """Installed mascot packs. `active` is the pack in use: the default pack when the
    chosen one is gone."""
    folder = _mascots_dir(request)
    wanted = app_settings.read_settings(session).mascot_pack
    active = mascots.active_pack(folder, wanted)
    return MascotList(
        active=active.id if active is not None else None,
        packs=[
            _pack_read(pack, active=active is not None and pack.id == active.id)
            for pack in mascots.list_packs(folder)
        ],
    )


@router.get("/mascots/{pack_id}/assets/{file_name}", include_in_schema=False)
def mascot_asset(pack_id: str, file_name: str, request: Request) -> FileResponse:
    """One picture or clip of a pack. Only files that the manifest declares are served.

    `FileResponse` answers a `Range` request with 206 and the part asked for, which is
    what a browser needs to loop and seek a video.
    """
    found = mascots.asset_path(_mascots_dir(request), pack_id, file_name)
    if found is None:
        raise HTTPException(status_code=404, detail="Not Found")
    path, media_type = found
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "max-age=3600"}
    if media_type == "image/svg+xml":
        headers["Content-Security-Policy"] = SVG_POLICY
    return FileResponse(path, media_type=media_type, headers=headers)
