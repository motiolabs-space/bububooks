"""Health endpoint."""

from fastapi import APIRouter, Request

from bububook import __version__
from bububook.core.settings import Settings
from bububook.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    settings: Settings = request.app.state.settings
    return HealthResponse(
        status="ok",
        app="bububook",
        version=__version__,
        ai_provider=settings.ai_provider,
        frontend_built=(settings.frontend_dist / "index.html").is_file(),
    )
