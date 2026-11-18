"""FastAPI application factory.

In production mode the same process serves the API under /api and the built
frontend (frontend/dist) for every other path.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response

from bububook import __version__
from bububook.api.router import api_router
from bububook.core.settings import Settings, get_settings

# Shown when the frontend has not been built yet. UI copy is Bahasa Indonesia.
FRONTEND_MISSING_HTML = """<!doctype html>
<html lang="id">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>BubuBook</title>
  </head>
  <body style="font-family: system-ui, sans-serif; margin: 3rem; color: #20372e">
    <h1>BubuBook</h1>
    <p>Tampilan belum dibangun. Jalankan <code>npm run build</code> di folder
    <code>frontend</code>, lalu muat ulang halaman ini.</p>
    <p>API sudah aktif di <a href="/api/health">/api/health</a>.</p>
  </body>
</html>
"""


def _resolve_static_file(dist: Path, requested: str) -> Path | None:
    """Return the file inside dist for a request path, or None. Blocks path traversal."""
    if not requested:
        return None
    root = dist.resolve()
    candidate = (root / requested).resolve()
    if candidate.is_file() and candidate.is_relative_to(root):
        return candidate
    return None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="BubuBook",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.include_router(api_router)

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend(full_path: str) -> Response:
        # Unknown API paths must stay JSON 404s, never the SPA shell.
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        dist = settings.frontend_dist
        index = dist / "index.html"
        if not index.is_file():
            return HTMLResponse(FRONTEND_MISSING_HTML)
        static_file = _resolve_static_file(dist, full_path)
        if static_file is not None:
            return FileResponse(static_file)
        # Single page app: every other path gets the shell.
        return FileResponse(index)

    return app
