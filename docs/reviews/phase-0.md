# Phase 0 review: Scaffold

Branch `phase-0` (6 commits, `b812ff7..0373958`), diffed against `master`.
Reviewed against `docs/PRD.md`, `docs/BUBUBOOK_BUILD.md` section 10 (Phase 0), and
`docs/reports/phase-0.md`. No source code was changed.

## Acceptance checks, run by the reviewer

| Check | Result | Evidence |
|---|---|---|
| `uv run pytest` passes | PASS | `.venv/Scripts/uv run pytest`: 15 passed, 1 warning (Starlette deprecation of httpx in the test client) |
| `bububook start` serves `/api/health` | PASS | Started on port 18799 with a temporary data folder; `GET /api/health` returned 200 JSON `{"status":"ok","app":"bububook","version":"0.1.0","ai_provider":"none","frontend_built":true}` |
| `bububook start` serves the frontend shell | PASS | Same process: `GET /` and `GET /transaksi` returned the built `index.html`; `GET /api/nope` and `GET /api` returned JSON 404 |
| `bash scripts/verify.sh` | PASS | Exit 0: ruff check, ruff format, mypy (23 files), pytest (15), eslint, prettier, typecheck, vitest (3), build |
| Lock file current | PASS | `uv lock --check --offline` resolved with no change |
| Deliverables: layout, tooling, `CLAUDE.md`, `.gitignore`, `.env.example`, health endpoint, shell, CI workflow | PASS, with one gap | All present. The CI workflow has never run (nothing is pushed); the report says so. |

Other checks:

- Path traversal: `/..%2F..%2Fpyproject.toml`, `/%2e%2e/%2e%2e/pyproject.toml`,
  `/..%5C..%5Cpyproject.toml`, `/assets/..%2F..%2F..%2Fpyproject.toml`,
  `/C:/Windows/win.ini`, `//etc/passwd` all returned the SPA shell, never a file outside `dist`.
- Outbound traffic: the built bundle contains no third-party URL (fonts are bundled). The one
  exception is `/api/docs`, see M1.
- User data and logging: nothing from `data/` or `samples/` is tracked; both are gitignored. No
  statement content is logged (no import code exists yet).
- Invented content: `content/links.json` has empty URLs and no handles. The only mention of
  Coach Ferra Trisiana is the approved neutral credit line. No statement parser exists.
- PostgreSQL and money math: no SQL, models, or money code in this phase. Nothing to judge.
- The server was stopped after the check and the temporary data folder removed.

## CRITICAL

None.

## HIGH

None.

## MEDIUM

### M1. `/api/docs` loads scripts from a third-party CDN
- File: `backend/bububook/main.py`, lines 47 to 53 (`docs_url="/api/docs"`).
- FastAPI's Swagger page pulls `swagger-ui-bundle.js` and `swagger-ui.css` from
  `cdn.jsdelivr.net`. PRD line 175 says the app runs fully offline and the only other outbound
  traffic is user-initiated channel links. The page is blank offline and makes a request to a
  third party from the app's own origin. No user data is sent, so this is not HIGH.
- Fix: set `docs_url=None` (keep `/api/openapi.json`), or enable docs only behind a
  development setting such as `BUBU_DEV_DOCS=true`. Add a test that `GET /api/docs` is a JSON 404
  by default.

### M2. Data folder depends on the current working directory
- File: `backend/bububook/core/settings.py`, lines 21 and 27 (`env_file=".env"`,
  `data_dir = Path("./data")`), versus line 33 where `frontend_dist` is anchored to `REPO_ROOT`.
- `bububook start` run from any other folder silently creates a second, empty `data/` there and
  ignores the project's `.env`. From Phase 1 on that means a second empty database, which a user
  will read as lost data.
- Fix: resolve a relative `data_dir` and the `.env` path against `REPO_ROOT` (a
  `field_validator` on `data_dir`, and `env_file=REPO_ROOT / ".env"`), and add a test that builds
  `Settings` after `monkeypatch.chdir(tmp_path)` and asserts the resolved path. Print the resolved
  data folder in the `start` banner.

### M3. Missing static files return the SPA shell with status 200
- File: `backend/bububook/main.py`, lines 66 to 70.
- `GET /assets/old-hash.js` or `/favicon.ico` returns `index.html` as `text/html` with 200. After
  a rebuild, a cached page that asks for an old hashed bundle gets HTML where it expects
  JavaScript, and the browser shows a blank page with a MIME error instead of a clear 404.
- Fix: return 404 when the path starts with `assets/` or its last segment has a file extension;
  use the shell fallback only for extension-less client routes. Add a test that
  `/assets/missing.js` returns 404.

## LOW

### L1. Health test depends on the caller's shell environment
- File: `backend/tests/conftest.py`, lines 14 to 20; `backend/tests/test_health.py`, line 15.
- The `settings` fixture disables `.env` but still reads `BUBU_*` from the environment, so
  `uv run pytest` (the spec's acceptance command) fails if the developer has
  `BUBU_AI_PROVIDER=ollama` exported. Only `scripts/verify.sh` unsets these.
- Fix: pass `ai_provider="none"` in the fixture, or add an autouse fixture that removes every
  `BUBU_*`, `ANTHROPIC_API_KEY`, and `OLLAMA_BASE_URL` with `monkeypatch.delenv`.

### L2. Traversal test is weak
- File: `backend/tests/test_frontend_serving.py`, lines 32 to 37.
- Only one encoded form is requested and only the absence of the secret text is asserted.
- Fix: parametrize over `..%2F`, `%2e%2e/`, `..%5C`, `assets/..%2F..%2F`, and an absolute path,
  and assert the response body is exactly the shell (or a 404 after M3).

### L3. Gaps in CLI and frontend tests
- Files: `backend/tests/test_cli.py`; `frontend/src/App.test.tsx`, lines 16 to 22 and 42 to 46.
- Not covered: `start --host`, `start` using `BUBU_PORT` when no `--port` is given, `doctor` with
  a built frontend, `python -m bububook`. On the frontend the rejected-fetch case renders but the
  error text is never asserted (only the HTTP 500 case is).
- Fix: add those four CLI tests; in the first frontend test add
  `expect(await screen.findByText(id.health.error)).toBeInTheDocument()`.

### L4. `start` banner prints the wrong address and does not warn on a public bind
- File: `backend/bububook/cli.py`, lines 34 to 36.
- The banner always says `http://localhost:<port>` even with `--host 0.0.0.0` or another address.
  The app has no login, so binding to a public interface exposes all financial data.
- Fix: print the real host, and when the host is not loopback print a one-line warning in Bahasa
  Indonesia that the app has no login and must sit behind a firewall or reverse proxy.

### L5. `--port` is not range-checked
- File: `backend/bububook/cli.py`, line 25.
- `--port 99999` reaches Uvicorn and fails with a raw traceback; `BUBU_PORT` is validated but the
  option is not.
- Fix: `typer.Option(min=1, max=65535, ...)`.

### L6. API key is stored as a plain string
- File: `backend/bububook/core/settings.py`, line 36.
- `anthropic_api_key: str` shows up in `repr(settings)` and in any debug log or traceback that
  prints the settings object.
- Fix: use `pydantic.SecretStr` now, before Phase 3 starts using it.

### L7. Uvicorn access log will record query strings
- File: `backend/bububook/cli.py`, lines 37 to 43.
- The access log prints the full request line. From Phase 2 on, `GET /api/transactions?search=...`
  would write description text into the log, against "never log raw statement contents".
- Fix: pass `access_log=False` to `uvicorn.run` (or add a log filter that drops the query
  string) and note it in `core/logging.py`.

### L8. `.env.example` does not list every supported variable
- File: `.env.example`, lines 1 to 11.
- `BUBU_HOST` and `BUBU_FRONTEND_DIST` are read by `Settings` but not documented.
- Fix: add both as commented lines with their defaults.

### L9. `REPO_ROOT` assumes a source checkout
- File: `backend/bububook/core/settings.py`, lines 11 and 33.
- `parents[3]` points outside the project when the package is installed as a normal wheel, so
  the frontend is reported as not built. It works today because `uv sync` installs it editable.
- Fix: keep as is for now, add a comment, and handle it in Phase 7 (ship `dist` as package data
  or set `BUBU_FRONTEND_DIST` in the Dockerfile).

### L10. README states the wrong minimum Node version
- File: `README.md`, line 13.
- It says Node.js 20 or newer; the installed Vite 8 requires `^20.19.0 || >=22.12.0`.
- Fix: write "Node.js 20.19 atau lebih baru (disarankan 22)" and add an `engines` field to
  `frontend/package.json`.

### L11. `HEAD /` returns 405
- File: `backend/bububook/main.py`, line 57.
- Uptime checkers and `curl -I` get "Method Not Allowed" from the shell route.
- Fix: use `@app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)`.

### L12. Header logo is a 118 kB image shown at 38 px
- File: `frontend/src/App.tsx`, lines 10 to 16; `frontend/src/assets/bububook-logo.webp`.
- Fix: export a small (about 96 px) version for the header and keep the large file for places
  that need it.

### L13. CI actions are pinned to tags and CI has never run
- File: `.github/workflows/ci.yml`, lines 16 to 31.
- `actions/*@v4` and `@v5` and an unpinned `pip install uv` are mutable. The workflow is also
  unverified on Linux and Python 3.12 (the report says so).
- Fix: pin `uv` to the version in `uv.lock`, consider pinning actions by commit SHA, and check
  the first run after the first push.

VERDICT: PASS
