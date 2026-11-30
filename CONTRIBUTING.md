# Contributing to BubuBook

Thank you for helping. BubuBook is a local-first personal finance app: a FastAPI
backend, a React frontend, and one process in production. The user guide is
[README.md](README.md) (Bahasa Indonesia). Product behavior is defined in
`docs/PRD.md`; the stack, data model, and phases are in `docs/BUBUBOOK_BUILD.md`.
When the two disagree on behavior, the PRD wins. `CLAUDE.md` holds the detailed
conventions of each module and is worth reading before a larger change.

The license has not been decided yet (see `docs/DECISIONS.md`), so there is no
LICENSE file. Do not add one.

## Setup

You need Python 3.12 or newer (CI runs 3.12; development is also done on 3.14),
Node.js 22.22.2+ (22 line), 24.15+ (24 line), or 26+ (the range in
`frontend/package.json` `engines`; a test holds it against the lock file), and Git. Nothing is installed globally: tools live in
the `.venv` folder of the project and in `frontend/node_modules`.

Linux and macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install uv
.venv/bin/uv sync --locked
cd frontend && npm ci && cd ..
```

Windows: the same, with `.venv\Scripts\` (PowerShell) or `.venv/Scripts/`
(Git Bash) instead of `.venv/bin/`. The commands below use `.venv/bin/`.

## Commands

```bash
.venv/bin/bububook start              # API and built frontend on http://localhost:8787
.venv/bin/bububook start --reload     # restart on backend changes
.venv/bin/bububook doctor             # environment check
.venv/bin/pytest                      # backend tests
.venv/bin/ruff check .                # lint
.venv/bin/ruff format .               # format
.venv/bin/mypy                        # type check (strict)

cd frontend
npm run dev                           # Vite on :5173, proxies /api to :8787
npm run build                         # output in frontend/dist, served by FastAPI
npm run lint
npm run format                        # prettier --write
npm run format:check
npm run typecheck
npm test                              # Vitest
```

For frontend work, run `bububook start` in one terminal and `npm run dev` in
another, then open <http://localhost:5173>.

## The verify script

```bash
bash scripts/verify.sh
```

It runs every lint and test command of the backend and the frontend (ruff, ruff
format, mypy, pytest, eslint, prettier, tsc, Vitest, the production build) and exits non-zero when any of them fails. It needs no network
and no Docker. CI runs the same script. Run it before you open a pull request,
and when you add a new kind of check, add it to the script.

On Windows, run it from Git Bash.

## Conventions

- **Language.** UI copy is Bahasa Indonesia. Code, comments, commit messages, and
  contributor docs are English.
- **Conventional commits**: `feat:`, `fix:`, `docs:`, `test:`, `chore:`,
  `build:`, with an optional scope such as `feat(frontend): ...`. Keep changes
  small and reviewable.
- **Tests alongside code.** Backend tests are pytest files in `backend/tests/`;
  frontend tests are Vitest files named `*.test.tsx` or `*.test.ts` next to the
  code they cover. Tests use synthetic fixtures and `tmp_path`, never `data/` or
  `samples/`. `backend/tests/conftest.py` blocks every network connection that
  leaves the machine, so AI providers are tested with mocked HTTP only. The suite
  must pass with `BUBU_AI_PROVIDER=none`.
- **One i18n file.** Every string the user sees in the frontend lives in
  `frontend/src/i18n/id.ts`. Do not write copy inline in a component.
- **Integer rupiah.** Money is an integer number of rupiah, never a float.
  Percentages are integer basis points (6000 = 60%). Money math goes through
  `backend/bububook/services/money.py`. Amounts are shown as `Rp1.250.000`.
- **Portable SQLAlchemy.** Use only SQLAlchemy features that work on both SQLite
  and PostgreSQL. No raw SQLite SQL, no `strftime`. Aggregates are SQL sums over
  date ranges, not Python loops over rows.
- **Thin routers.** Routers in `backend/bububook/api/` validate and delegate.
  Services in `backend/bububook/services/` raise the errors of
  `services/errors.py` with a Bahasa Indonesia message.
- **Tone.** The mascot is warm and funny and never shames the user.

### Privacy rules

- All user data stays on the machine of the user. The only outbound traffic
  allowed is the optional AI provider and links the user opens in their own browser.
- Never read, print, log, or commit anything from `data/` or `samples/`.
- Never log raw statement contents, file names, or transaction descriptions. Log
  ids, statuses, and counts.
- Only the date, amount, and description of a transaction may go to an AI
  provider, with account, card, and phone numbers masked to their last 4 digits.
  Everything sent out is shaped in `backend/bububook/ai/base.py` and masked by
  `backend/bububook/ai/privacy.py`; do not send data from anywhere else.
- Never hard-code a model name. It comes from `BUBU_AI_MODEL`.
- The app has no login. Keep the default bind address `127.0.0.1`.

### No invented statement formats

A source-specific parser may only be written from a real sample file that the
owner has placed in `samples/`. Do not write a parser from memory or from a guess
at the format of a bank. Without a sample, the generic CSV/XLSX importer and the
PDF text path are the answer. The plugin contract (`StatementParser` in
`backend/bububook/parsers/base.py`) and the steps are described in the README
section "Menambah plugin parser". Tests for a plugin use synthetic data shaped
like the sample, never the sample itself.

### No invented content

Do not invent channel URLs or handles for `content/links.json`, or links, partner
names, prices, rates, or product claims for `content/addons.json`, and do not write
any content (bio, quotes, advice) under the name of Coach Ferra Trisiana. The
credit is the single line "Metode 3 Warna Uang oleh Coach Ferra Trisiana".

## Adding a migration

Models live in `backend/bububook/models/tables.py`. Every schema change needs an
Alembic migration; `backend/tests/test_migrations.py` fails when the models and
the migrations drift apart.

1. Change the model.
2. Generate the migration from the repo root. The command compares the models
   with the database in `BUBU_DATA_DIR`, which must be at the latest revision
   first. Point it at a scratch folder to keep your own data out of it:

   ```bash
   export BUBU_DATA_DIR=/tmp/bubu-migrate
   mkdir -p "$BUBU_DATA_DIR"
   .venv/bin/alembic upgrade head
   .venv/bin/alembic revision --autogenerate -m "describe the change"
   unset BUBU_DATA_DIR
   ```

   The new file appears in `backend/alembic/versions/`.

3. Read the generated file and fix it by hand where needed. Migrations run in
   batch mode (`render_as_batch=True`) so they work on SQLite and PostgreSQL.
   Enums are stored as strings. Keep the file free of app imports.
4. Write the `downgrade` too, and add or extend a test.
5. Run `bash scripts/verify.sh`.

The app upgrades the database by itself on every start, so users never run
Alembic by hand.

## Dependencies

Add a backend dependency to `pyproject.toml`, then run `.venv/bin/uv lock` and
`.venv/bin/uv sync --locked`, and commit `uv.lock`. Add a frontend dependency
with `npm install <name>` in `frontend/` and commit `package-lock.json`. A
test fails when `uv.lock` no longer matches `pyproject.toml`.

## Docker

`Dockerfile` builds the frontend, installs the locked backend dependencies, and
runs `bububook start` as a non-root user. `docker-compose.yml` publishes the app
on `127.0.0.1:8787` and keeps the data in a named volume. `docker-compose.vpn.yml`
is an optional second file that also publishes on the private address in
`BUBU_VPN_ADDR` (README, "Pasang di VPS"); it has no default on purpose.

```bash
docker compose config            # validate the compose file (no daemon needed)
docker compose up -d --build     # build and start
docker compose ps                # the service should become "healthy"
docker compose down              # stop; the data volume is kept
bash scripts/docker-check.sh     # full check in a throwaway project and volume
```

`scripts/docker-check.sh` builds the image under its own tag
(`bububook-check:local`, through `BUBU_IMAGE`), starts it on port 18787 under its own
Compose project, checks the app, the non-root user, the healthcheck, and that data
survives a new container on the same volume, then removes the containers, the
volume, and that image. The image of a real install (`bububook:local`) is not
touched. It needs a running Docker daemon and network access; CI runs it in the `docker` job.
`backend/tests/test_packaging.py` checks the packaging files without Docker.

## Release package (double-click install)

```bash
bash scripts/make-release.sh     # writes release/BubuBook-<version>.zip (gitignored)
```

The script refuses to run with uncommitted changes: the zip holds the tracked files
named in `RELEASE_PATHS` as of the last commit, plus a fresh `frontend/dist`. It checks
that no `data`, `samples`, `docs`, tests, `.env`, or database file got in. The zip is what
a non-technical user unpacks; `Pasang BubuBook.bat` (or `pasang.sh`) then creates `.venv`
and runs `uv sync --locked --no-dev`, and `Jalankan BubuBook.bat` starts the app and opens
the browser. To try it, unpack the zip into a temp folder and run
`"Pasang BubuBook.bat" /quiet /noshortcut` from `cmd.exe`; `BUBU_SHORTCUT_DIR` sends the
shortcut to a folder of your choice and `BUBU_NO_BROWSER=1` keeps the launcher from
opening a browser. The Windows path was tested on Windows 11 with Python 3.14, and the
"Python is missing" branch (a pinned uv in `.tools/` fetches a private Python into
`.python/`) by running the installer with a `PATH` that holds only the Windows folders.
When `UV_VERSION` changes, change `UV_SHA256` in `Pasang BubuBook.bat` with it. The
shell scripts on macOS were not run, and `pasang.sh` still needs a Python on the machine.

## Pull requests

- One topic per pull request, with tests.
- `bash scripts/verify.sh` passes.
- Docs updated when behavior, commands, or configuration change (README.md in
  Bahasa Indonesia, this file and `CLAUDE.md` in English).
- No user data, no secrets, no files from `data/` or `samples/`.
