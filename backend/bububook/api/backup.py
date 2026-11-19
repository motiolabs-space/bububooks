"""Backup download endpoint."""

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from bububook.api.deps import TodayDep
from bububook.core.settings import Settings
from bububook.services import backup as backup_service
from bububook.services.imports import staging_path

router = APIRouter(tags=["backup"])


@router.get("/backup")
def download_backup(request: Request, today: TodayDep) -> FileResponse:
    """A consistent copy of the database, as a file the user keeps somewhere safe.

    To restore: stop the app and put the file back as `bububook.db` in the data folder.
    """
    settings: Settings = request.app.state.settings
    # Written inside the data folder (never a shared temp folder) and removed after
    # sending; a copy left by a stopped run is removed by `clean_staging` at start.
    target = staging_path(settings, "backup.db")
    try:
        backup_service.write_backup(request.app.state.engine, target)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return FileResponse(
        target,
        media_type="application/vnd.sqlite3",
        filename=f"bububook-cadangan-{today.isoformat()}.db",
        headers={"Cache-Control": "no-store"},
        background=BackgroundTask(target.unlink, missing_ok=True),
    )
