# Phase 7 report: packaging and docs

Branch `phase-7`. Build machine: Windows 11, Python 3.14.3, Node 26, uv 0.13.9.
Docker CLI 29.9.1 is installed, but the daemon was not running and starting it was
not allowed, so **no image was built and no container was started**.

## What was built

### Packaging

- `Dockerfile`: three stages. `node:24-slim` builds the frontend (`npm ci`,
  `npm run build`); `python:3.12-slim` installs the locked backend dependencies with
  uv (`uv sync --locked --no-dev`, uv pinned to 0.13.9); the runtime stage
  (`python:3.12-slim`) holds `/app` (backend, `.venv`, `frontend/dist`, `content/`,
  `mascots/`). One process (`bububook start`) serves the API and the frontend on
  port 8787, bound to `0.0.0.0` inside the container. Runs as user `bubu` (uid 1000);
  `/app` is read-only for it, `/data` is the volume. `HEALTHCHECK` calls
  `/api/health`.
- `docker-compose.yml`: publishes `127.0.0.1:${BUBU_PORT:-8787}:8787` (never a public
  address; there is no switch for it), named volume `bububook-data` at `/data`,
  AI settings passed from `.env`, `cap_drop: ALL`, `no-new-privileges`, `init`,
  `restart: unless-stopped`. Commented volume lines show how to mount an own
  `content/links.json` and an extra mascot pack.
- `.dockerignore`: keeps `data/`, `samples/`, `logs/`, `.env`, `.venv/`,
  `node_modules/`, `.git/`, all of `docs/` (so `docs/design-reference/` too),
  tests, and caches out of the build context.
- `scripts/docker-check.sh`: the acceptance check as a script (build, start, health,
  frontend, non-root user, port bound to 127.0.0.1, mascot pack, create a record,
  backup download, new container on the same volume, record still there, container
  healthy). It uses its own Compose project (`bububook-check`), its own volume, and
  port 18787, and removes them at the end, so a real install is never touched.
- `.github/workflows/ci.yml`: new `docker` job that runs that script.
- `uv.lock` refreshed: it had been behind `pyproject.toml` since Phase 3 (`httpx2`
  missing, `httpx` still listed), so `uv sync --locked` in CI and in the image would
  have refused it. Three packages removed, no version changed.
- `.env.example`: `BUBU_HOST` documented; `OLLAMA_BASE_URL` commented out (same
  default) so that a copied file does not point a container at itself.

### Backup (the gap left by Phase 6; PRD F8, kickoff row 9)

- `GET /api/backup` (`api/backup.py`, `services/backup.py`): one consistent copy of
  the database, made with the SQLite backup API of the driver connection (no SQL),
  written inside the data folder, sent as `bububook-cadangan-YYYY-MM-DD.db`, and
  removed after sending. A database that is not SQLite gets a clear 400.
- Pengaturan: button "Unduh cadangan" and a new hint that explains restoring.
- No restore endpoint: restoring is replacing `bububook.db` while the app is stopped
  (documented), which keeps a destructive action out of an app without login.

### Review finding fixed

- Phase 2 review, M6 (the deferred part, flagged for the VPS phase):
  `core/limits.BodyLimitMiddleware` refuses a request whose Content-Length is above
  the upload limit (25 MB plus 1 MB for the form) with 413, before the body is read.

### Docs

- `README.md` (Bahasa Indonesia): what BubuBook is; install on a laptop (Windows,
  macOS, Linux, with uv, tested Python and Node); install on a VPS with Docker and
  three safe ways to reach it (SSH tunnel, private network, reverse proxy with
  authentication); `.env` keys; AI is optional and exactly what is and is not sent;
  importing; backup and restore (laptop and Docker); `content/links.json` (URLs left
  empty, none invented); parser plugins (the real `StatementParser` contract, real
  samples only); mascot packs (the real manifest format, `bubu` as the example).
  Credit: the single line "Metode 3 Warna Uang oleh Coach Ferra Trisiana". License:
  stated as not decided yet. No LICENSE file.
- `CONTRIBUTING.md` (English): setup, commands, verify script, conventions, privacy
  rules, no invented formats or content, how to add a migration, dependencies,
  Docker, pull requests.
- `CLAUDE.md`: packaging, backup, body limit, and the "documented commands must be
  real" rule. `docs/ASSUMPTIONS.md`: ten lines for this phase.

### Tests added

- `backend/tests/test_backup.py` (4): the backup is a whole SQLite file with the
  user's rows and passes `PRAGMA integrity_check`; nothing is left in the data
  folder; a restored backup starts as the same book; not-SQLite is refused; an
  oversized Content-Length is refused before the body is read.
- `backend/tests/test_packaging.py` (6): every `COPY` source exists and is not
  ignored; non-root user, healthcheck, one process, Python 3.12, locked install; user
  data and secrets are in `.dockerignore`; compose publishes only on 127.0.0.1 with a
  named volume at `/data`; `uv.lock` matches `pyproject.toml` (this test fails on the
  old lock file).
- `frontend/src/pages/Pengaturan.test.tsx`: the backup link.

## Acceptance check

| Check (build spec, Phase 7) | Result |
|---|---|
| `docker compose up` gives a working app at port 8787 with data persisted in a volume | **NOT RUN** (Docker daemon not running on this machine) |

What was checked instead, without Docker:

| Substitute check | Result |
|---|---|
| `docker compose config` parses the file: port `127.0.0.1:8787`, volume `bububook_bububook-data` at `/data` | PASS |
| Every path the Dockerfile copies from the context exists and is not ignored (`test_packaging.py`) | PASS |
| `uv sync --locked --no-dev` and `--no-install-project` resolve against the lock (dry run) | PASS |
| `npm run build` (the frontend stage's command) | PASS (Node 26, not Node 24) |
| `package-lock.json` holds the Linux binaries of the native build tools | PASS |
| The same single process started locally with a scratch data folder: `/api/health` ok, `/` serves the frontend, an account created, `/api/backup` returns a SQLite file, process stopped and started again, account still there | PASS |
| The healthcheck command (`python -c "urllib.request.urlopen(...)"`) against that process | PASS |
| The checks of `scripts/docker-check.sh` (its `expect` function and backup test) against that process; its "daemon not reachable" exit | PASS |

### What the owner should run

With Docker Desktop started, from the repo root in Git Bash:

```bash
bash scripts/docker-check.sh
```

It must end with `DOCKER CHECK OK`. It removes its own containers and volume. Or by
hand:

```bash
docker compose up -d --build
curl http://localhost:8787/api/health
curl -X POST http://localhost:8787/api/accounts -H "Content-Type: application/json" -d '{"name":"Uji","type":"cash","institution":null}'
docker compose restart
curl http://localhost:8787/api/accounts      # the account is still listed
docker compose ps                            # "healthy"
docker compose down                          # add -v to remove the test volume too
```

## Verify output (`bash scripts/verify.sh`)

```
PASS: backend: ruff check
PASS: backend: ruff format --check
PASS: backend: mypy
811 passed in 89.35s
PASS: backend: pytest
PASS: frontend: eslint
PASS: frontend: prettier --check
PASS: frontend: typecheck
Test Files 17 passed (17), Tests 90 passed (90)
PASS: frontend: vitest
PASS: frontend: build
VERIFY OK: all checks passed
```

The script is unchanged: the new checks are pytest and Vitest tests, which it already
runs. It still needs no network and no Docker.

## Documented commands: how each was checked

- Run here: `uv sync --locked`, `npm run build`, `bububook start` (with `--help` for `--host`, `--port`,
  `--reload`), `doctor`, `import`, `categorize` (help and tests), `pytest`, `ruff`,
  `mypy`, all `npm run` scripts, `alembic upgrade head` and `alembic check` with
  `BUBU_DATA_DIR` set to a scratch folder, `curl -o ... /api/backup`,
  `docker compose config`, `uv lock`.
- Not run again, since the environment already exists: `python -m venv .venv`,
  `pip install uv`, `npm ci` (CI uses the same three commands).
- Checked against the code, not run: the macOS/Linux forms (`.venv/bin/...`, the same
  as CI uses), `alembic revision --autogenerate` (not run, to avoid creating a
  migration file; the command is the one in `alembic.ini` and `CLAUDE.md`).
- **Not run (need the Docker daemon):** `docker compose up -d --build`, `ps`, `logs`,
  `restart`, `down`, and the Docker restore command
  (`docker compose run --rm --no-deps -T bububook sh -c 'cat > /data/bububook.db' < file`).
- Not run (need another machine): `ssh -L 8787:127.0.0.1:8787 ...`, `git clone`
  (the address is the repo named in the build spec; this checkout has no remote).

## Skipped or uncertain

- The image has never been built. Risks that only a real build shows: the frontend
  build under Node 24 (only Node 26 was used here), dependency wheels for Python
  3.12 on Linux (CI is configured for 3.12, but no CI run was seen), file ownership
  of a fresh named volume (expected: taken from `/data` in the image, owner `bubu`).
- The new `docker` CI job has never run.
- The README gives no reverse proxy configuration, only the requirements, because
  none could be tested.
- A host folder as inbox for the container is not documented (ownership of a bind
  mount depends on the host); the README recommends uploading through the Impor page.
- Backup covers the database only, not the original statement files in
  `processed/` and `failed/`; the README says so.
- Left open from earlier reviews: Phase 2 M6 read-only, row-limited XLSX reader;
  Phase 5 M2 (index for the mood read); Phase 6 M3 (rules and category mapping
  screen); all LOW findings. PostgreSQL was not tried (Phase 1 review note): no
  database server was available without Docker.
- No LICENSE file (none chosen). No channel URL was written anywhere.
