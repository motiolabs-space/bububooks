# Phase 0 report: Scaffold

Branch: `phase-0`. Scope: Phase 0 of `docs/BUBUBOOK_BUILD.md` only.

## Plan that was followed

1. Root tooling: `.gitattributes` (LF), `.gitignore`, `.env.example`, `pyproject.toml`, `uv.lock`.
2. Backend package with settings, app factory, health endpoint, static frontend serving, CLI.
3. Frontend shell: Vite, React, TypeScript, Tailwind, ESLint, Prettier, Vitest.
4. `scripts/verify.sh`, CI workflow, `CLAUDE.md`, minimal `README.md`, `content/links.json`.

## What was built

**Tooling**
- `.gitattributes` forces LF for all text files (and `*.sh` explicitly); binary types are marked.
- `.gitignore` covers `data/`, `samples/`, `logs/`, `.env`, `.venv/`, caches, `node_modules/`, `frontend/dist/`.
- `.env.example` with the variables from build spec section 5.
- `pyproject.toml` at the repo root (`requires-python >=3.12`, hatchling, ruff, strict mypy with the
  pydantic plugin, pytest) and a committed `uv.lock`. Project-local `.venv` on Python 3.14.3 with uv
  installed inside it. Every dependency had a wheel for 3.14; no version workaround was needed.

**Backend (`backend/bububook/`)**
- `core/settings.py`: pydantic-settings, `BUBU_*` variables plus `ANTHROPIC_API_KEY` and
  `OLLAMA_BASE_URL`, data folder paths, `ensure_data_dirs()`.
- `core/logging.py`: logging setup.
- `main.py`: `create_app()` factory. `/api/*` is the API; every other path serves the built frontend
  (`frontend/dist`) with a single page app fallback, path traversal blocked, and a Bahasa Indonesia
  placeholder page when the frontend has not been built. Unknown `/api/*` paths stay JSON 404.
- `api/health.py`: `GET /api/health` returns status, app, version, AI provider, and whether the
  frontend is built.
- `cli.py`: `bububook start` (Uvicorn, port from `BUBU_PORT`, default 8787, binds 127.0.0.1) and
  `bububook doctor`.
- Empty packages for `models`, `schemas`, `services`, `parsers`, `parsers/plugins`, `ai`;
  `backend/alembic/` reserved for Phase 1.
- Tests (`backend/tests/`, 15 tests): health, frontend serving and SPA fallback, path traversal,
  settings defaults and environment, CLI help, doctor, and start.

**Frontend (`frontend/`)**
- Vite 8, React 19, TypeScript 6, Tailwind CSS 4 with the design tokens from `docs/DESIGN_NOTES.md`,
  Plus Jakarta Sans bundled locally (no request to Google).
- Shell page: brand header, greeting from Bubu, live server status badge from `/api/health`, and the
  credit line. All strings are in `src/i18n/id.ts`.
- `src/api/client.ts` and `src/api/health.ts`; folders `pages/`, `components/`, `mascot/`, `api/`, `i18n/`.
- ESLint 10 (flat config), Prettier, Vitest with Testing Library (3 tests).

**Other**
- `scripts/verify.sh`: ruff check, ruff format check, mypy, pytest, eslint, prettier check,
  TypeScript check, Vitest, frontend build. Detects `.venv/Scripts` or `.venv/bin`. No network, no Docker.
- `.github/workflows/ci.yml`: installs dependencies, then runs `scripts/verify.sh`.
- `CLAUDE.md`: conventions and commands. `README.md`: short Bahasa Indonesia stub (full guide is Phase 7).
- `content/links.json` with empty URLs and `content/README.md`.

## Acceptance checks

| Check | Result | Evidence |
|---|---|---|
| `uv run pytest` passes | PASS | `.venv/Scripts/uv run pytest`: 15 passed |
| `bububook start` serves `/api/health` | PASS | Started on a test port; `GET /api/health` returned 200 with `{"status":"ok","app":"bububook","version":"0.1.0","ai_provider":"none","frontend_built":true}` |
| `bububook start` serves the frontend shell | PASS | Same process; `GET /` returned the built `index.html` with the hashed JS and CSS; `GET /api/nope` returned a JSON 404 |

Phase 0 deliverables: repo layout PASS, tooling PASS, `CLAUDE.md` PASS, `.gitignore` PASS,
`.env.example` PASS, health endpoint PASS, empty frontend shell PASS, CI workflow (lint + tests)
written but not executed (see below).

## Verify output (summary)

`bash scripts/verify.sh` in Git Bash on Windows, exit code 0:

```
PASS: backend: ruff check
PASS: backend: ruff format --check
PASS: backend: mypy                  (no issues in 23 source files)
PASS: backend: pytest                (15 passed, 1 warning)
PASS: frontend: eslint
PASS: frontend: prettier --check
PASS: frontend: typecheck
PASS: frontend: vitest               (3 passed)
PASS: frontend: build
VERIFY OK: all checks passed
```

## Skipped or uncertain

- **CI workflow not executed.** Nothing is pushed, so `.github/workflows/ci.yml` has never run on
  GitHub. It runs the same `scripts/verify.sh` on Python 3.12 and Node 22.
- **`verify.sh` on Linux not executed.** The script picks `.venv/bin` when `.venv/Scripts` is absent,
  but it was only run on Windows Git Bash.
- **Python 3.12 not tested.** Only 3.14.3 exists on this machine. The code targets 3.12 syntax
  (ruff `py312`, mypy `python_version = 3.12`).
- **pytest warning.** Starlette prints a deprecation warning about using `httpx` with its test
  client. The build spec names httpx, so it is kept; the tests pass.
- **Not built in this phase on purpose:** `bububook import` (Phase 2), `mascots/bubu/` (Phase 5),
  Dockerfile and `docker-compose.yml` (Phase 7), full README (Phase 7). Dependencies that no code
  uses yet (SQLAlchemy, Alembic, pandas, pdfplumber, watchdog, AI SDKs) are added in their phases,
  so their Python 3.14 wheels are not yet confirmed.
- **Browser check not done.** The shell was verified through HTTP responses and Vitest, not by
  opening it in a browser.
- **`content/links.json`:** URLs are empty as required. The card description is only the platform
  name; the owner supplies real text.
- No LICENSE file was added (none chosen in `docs/DECISIONS.md`).
- New assumptions are appended to `docs/ASSUMPTIONS.md` (lines starting with "Phase 0:").
