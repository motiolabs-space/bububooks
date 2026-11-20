"""Import endpoints: upload, history, and column mapping confirmation."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from bububook.api.deps import PathId, TodayDep
from bububook.core.db import get_session
from bububook.core.settings import Settings
from bububook.models import ImportFile
from bububook.schemas.imports import (
    DbId,
    ImportRead,
    ImportUploadResult,
    MappingConfirm,
    MappingPreviewRead,
)
from bububook.services import imports as service
from bububook.services.errors import DomainError, InvalidInputError

router = APIRouter(prefix="/imports", tags=["imports"])

SessionDep = Annotated[Session, Depends(get_session)]
ImportId = PathId

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
UPLOAD_CHUNK = 1024 * 1024


class UploadTooLargeError(DomainError):
    status_code = 413


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(_settings)]


@router.get("", response_model=list[ImportRead])
def list_imports(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=service.MAX_HISTORY_PAGE)] = service.DEFAULT_HISTORY_PAGE,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
) -> Sequence[ImportFile]:
    """The import history, newest first. Without parameters: the latest 200."""
    return service.list_imports(session, limit=limit, offset=offset)


@router.post("", response_model=ImportUploadResult, status_code=status.HTTP_201_CREATED)
def upload_import(
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    today: TodayDep,
    file: Annotated[UploadFile, File()],
    account_id: Annotated[DbId | None, Form()] = None,
) -> ImportUploadResult:
    """Upload one statement file. Answers 200 instead of 201 when it was imported before."""
    name = file.filename or ""
    if not name.strip():
        raise InvalidInputError("Pilih berkas yang ingin diimpor.")
    staged = service.staging_path(settings, name)
    try:
        written = 0
        with staged.open("wb") as target:
            while chunk := file.file.read(UPLOAD_CHUNK):
                written += len(chunk)
                if written > MAX_UPLOAD_BYTES:
                    raise UploadTooLargeError("Berkas terlalu besar. Batasnya 25 MB.")
                target.write(chunk)
        if written == 0:
            raise InvalidInputError("Berkas ini kosong.")
        outcome = service.import_path(
            session,
            settings,
            staged,
            original_name=name,
            account_id=account_id,
            ai=getattr(request.app.state, "ai", None),
            today=today,
        )
    finally:
        # The pipeline moves the file away; this only clears what an error left behind.
        staged.unlink(missing_ok=True)
    if outcome.duplicate:
        response.status_code = status.HTTP_200_OK
    result = ImportUploadResult.model_validate(outcome.import_file)
    result.duplicate = outcome.duplicate
    return result


@router.get("/{import_id}", response_model=ImportRead)
def get_import(import_id: ImportId, session: SessionDep) -> ImportFile:
    return service.get_import(session, import_id)


@router.get("/{import_id}/preview", response_model=MappingPreviewRead)
def preview_import(
    import_id: ImportId, session: SessionDep, settings: SettingsDep
) -> service.MappingPreview:
    """Column names, sample rows, and the guessed mapping of a file that waits for one."""
    return service.preview_import(session, settings, import_id)


@router.post("/{import_id}/mapping", response_model=ImportRead)
def confirm_mapping(
    request: Request,
    import_id: ImportId,
    data: MappingConfirm,
    session: SessionDep,
    settings: SettingsDep,
    today: TodayDep,
) -> ImportFile:
    """Confirm the columns of a waiting CSV/XLSX file and import it."""
    return service.confirm_mapping(
        session,
        settings,
        import_id,
        data.mapping,
        account_id=data.account_id,
        remember=data.remember,
        today=today,
        ai=getattr(request.app.state, "ai", None),
    )
