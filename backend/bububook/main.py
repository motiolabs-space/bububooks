"""FastAPI application factory.

In production mode the same process serves the API under /api and the built
frontend (frontend/dist) for every other path.
"""

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from bububook import __version__
from bububook.ai import build_provider
from bububook.api.imports import MAX_UPLOAD_BYTES
from bububook.api.router import api_router
from bububook.core.db import make_engine, make_session_factory
from bububook.core.hosts import HostCheckMiddleware, allowed_hosts
from bububook.core.limits import BodyLimitMiddleware
from bububook.core.logging import protect_access_log, quiet_dropped_connections
from bububook.core.migrations import upgrade_database
from bububook.core.settings import Settings, get_settings
from bububook.parsers.generic_csv import warm_up as warm_up_xlsx
from bububook.services.categorize import backfill_once
from bububook.services.checkins import current_day
from bububook.services.errors import DomainError
from bububook.services.imports import clean_staging
from bububook.services.ledger import sync_ledger
from bububook.services.seed import seed_database
from bububook.services.strategy_changes import apply_due
from bububook.services.watcher import InboxWatcher

REQUEST_OVERHEAD_BYTES = 1024 * 1024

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


def _looks_like_a_file(requested: str) -> bool:
    """True for a path under assets/ or one whose last segment has a file extension.

    Client routes have no extension, so they still get the app shell.
    """
    last_segment = requested.rsplit("/", 1)[-1]
    return requested.startswith("assets/") or "." in last_segment.strip(".")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    # Whoever starts the server: the access log never holds a query string.
    protect_access_log()
    # And a browser that drops a connection is not an ERROR with a traceback.
    quiet_dropped_connections()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # A provider that cannot work (no model name, no key) stops the start with a
        # clear message instead of failing later in the middle of an import.
        ai = build_provider(settings)
        # Open the database, bring it to the latest schema, and seed a fresh one.
        settings.ensure_data_dirs()
        engine = make_engine(settings.database_url)
        watcher: InboxWatcher | None = None
        try:
            upgrade_database(engine)
            session_factory = make_session_factory(engine)
            with session_factory() as session:
                seed_database(session)
                # Rows imported before categorization existed (rules only, no AI call).
                backfill_once(session)
                # A strategy change scheduled for a month that has come by now.
                apply_due(session, current_day())
                # Incomes without allocations and expenses without a fund (rows
                # from before the allocation phase, or from an interrupted import).
                sync_ledger(session)
            app.state.engine = engine
            app.state.session_factory = session_factory
            # Categorizes transactions and reads PDF statement lines. `none` does neither.
            app.state.ai = ai
            clean_staging(settings)
            if settings.watch_inbox:
                watcher = InboxWatcher(settings, session_factory, ai=ai)
                watcher.start()
            app.state.inbox_watcher = watcher
            # The first XLSX import should not wait for the spreadsheet library to load.
            threading.Thread(target=warm_up_xlsx, name="xlsx-warm-up", daemon=True).start()
            yield
        finally:
            if watcher is not None:
                watcher.stop()
            engine.dispose()

    app = FastAPI(
        title="BubuBook",
        version=__version__,
        # The Swagger page loads its scripts from a CDN, which breaks "fully offline".
        # The schema itself stays available at /api/openapi.json.
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    # The largest honest request is one upload; the form around the file needs a little room.
    app.add_middleware(BodyLimitMiddleware, max_bytes=MAX_UPLOAD_BYTES + REQUEST_OVERHEAD_BYTES)
    # Added last, so it runs first: a request under a foreign name reaches nothing.
    app.add_middleware(
        HostCheckMiddleware, allowed=allowed_hosts(settings.allowed_hosts, settings.host)
    )
    app.include_router(api_router)

    @app.exception_handler(DomainError)
    def domain_error(request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    # HEAD too: `curl -I` and uptime checkers ask for the page that way.
    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def frontend(full_path: str) -> Response:
        # Unknown API paths must stay JSON 404s, never the SPA shell.
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        dist = settings.frontend_dist
        index = dist / "index.html"
        if not index.is_file():
            return HTMLResponse(FRONTEND_MISSING_HTML)
        static_file = _resolve_static_file(dist, full_path)
        if static_file is not None and static_file.resolve() != index.resolve():
            return FileResponse(static_file)
        # A file that is not there is a 404, not the shell: a page kept from before an
        # update asks for an old hashed bundle and must not get HTML in its place.
        if static_file is None and _looks_like_a_file(full_path):
            raise HTTPException(status_code=404, detail="Not Found")
        # Single page app: every other path gets the shell. The shell names the hashed
        # bundle, so the browser must ask again each time; a shell kept from before an
        # update would keep loading the old app.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app
