"""Add-on catalog endpoint."""

from fastapi import APIRouter, Request

from bububook.core.settings import Settings
from bububook.schemas.addons import AddonRead
from bububook.services import addons

router = APIRouter(tags=["addons"])


@router.get("/addons", response_model=list[AddonRead])
def list_addons(request: Request) -> list[AddonRead]:
    """The optional extras of `content/addons.json`, each with its status.

    The server only reads the local file; it never contacts a partner.
    """
    settings: Settings = request.app.state.settings
    return [
        AddonRead.model_validate(addon, from_attributes=True)
        for addon in addons.load_addons(settings.content_dir)
    ]
