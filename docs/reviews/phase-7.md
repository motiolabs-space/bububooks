# Review: Phase 7 (Packaging and docs)

**Docker acceptance check: NOT RUN.** `docker info` was run once by the reviewer: the CLI
(29.9.1) is installed but the daemon is not reachable (`failed to connect to the docker API
at npipe:////./pipe/dockerDesktopLinuxEngine`). Docker Desktop was not started and no system
configuration was changed. By the process rules this is an acceptance check that is NOT RUN,
not a FAIL. `Dockerfile`, `docker-compose.yml`, and `.dockerignore` were instead read line by
line against the repo (results below): **no concrete defect was found that would make the
build or the container fail.** The owner still has to run `bash scripts/docker-check.sh` once
with the daemon up; until then the image, the new CI `docker` job, and every Docker command in
the README are unproven.

Branch `phase-7`, commits `phase-6-done..8eeb64a` (5 commits, 23 files). Reviewed against
`docs/PRD.md` and `docs/BUBUBOOK_BUILD.md` (Phase 7). No source code was changed. No network
was called. All probes used scratch data folders, never the project's `data/`.

## How it was checked

- `bash scripts/verify.sh`, run once by the reviewer: `VERIFY OK`, exit 0 (ruff, ruff format,
  mypy, pytest 811 passed, eslint, prettier, typecheck, Vitest 17 files / 90 tests, build).
  This matches the report.
- The app started as one process (`python -m bububook start`) on a scratch data folder and a
  spare port: `/api/health` ok with `frontend_built: true`, `/` serves `<!doctype html>`, an
  account created, `GET /api/backup` downloaded, process stopped, the backup put in a second
  scratch folder as `bububook.db`, app started there, account present. PASS.
- Backup probes: taken while another connection held an open, uncommitted write transaction
  (200 in 0.02 s, `PRAGMA integrity_check` = ok, the uncommitted change is not in the copy);
  six downloads at once (all 200); `pending/` empty afterwards; query parameters
  (`?path=../../etc/passwd&file=...`) are ignored; `POST` and `HEAD` give 405; a sub-path
  gives 404. The endpoint takes no input at all.
- Documented commands run on scratch folders: `bububook doctor`, `bububook import <file>`,
  `bububook import` (empty inbox), `bububook categorize --no-ai`, `categorize --all --no-ai`,
  `alembic upgrade head` and `alembic check` with `BUBU_DATA_DIR` set, `uv lock --check
  --offline` (lock is current), `docker compose config` (port `127.0.0.1:8787`, volume
  `bububook_bububook-data` at `/data`).
- README examples checked against the code: the parser skeleton satisfies
  `isinstance(..., StatementParser)`; a minimal mascot pack written from the README table
  (three mood assets, a single string message) is listed by `list_packs`; every `.env` key in
  the table exists in `core/settings.py` with the stated default; CLI options, endpoint
  paths, folder names, menu labels (`Ekspor & cadangan`, `Unduh cadangan`, `Ekspor transaksi
  (CSV)`, `Ekspor alokasi (CSV)`, `Paket maskot`), head-text sizes (4.096 bytes, 20 rows,
  first PDF page), mascot limits (256 KB, 20 lines, 300 characters, 40-character id, image
  types, fallbacks), `links.json` fields and the https rule all match.

### Static review of the packaging (in place of the build)

| Item | Result |
|---|---|
| Every `COPY` source exists and is not excluded by `.dockerignore` (`frontend/package.json`, `frontend/package-lock.json`, `frontend/`, `pyproject.toml`, `uv.lock`, `README.md`, `alembic.ini`, `backend/bububook`, `backend/alembic`, `content`, `mascots`) | OK |
| `README.md` (needed by `readme = "README.md"` for the hatchling build) is copied before the project install | OK |
| `uv sync --locked --no-dev` twice (deps, then project, editable); `uv.lock` current; cp312 manylinux wheels for x86_64 and aarch64 are in the lock; uv pinned to 0.13.9 (the version used here) | OK |
| `npm ci` + `npm run build` in `node:24-slim`; `package-lock.json` has the linux x64/arm64 gnu binaries for rolldown, lightningcss, tailwind oxide; the Vite config reads nothing outside `frontend/` | OK |
| Editable install keeps `REPO_ROOT` = `/app`, so `backend/alembic`, `frontend/dist`, `content/`, `mascots/` are found; `.venv` is copied to the same path with the same base image | OK |
| Entry `CMD ["bububook", "start"]` = `[project.scripts] bububook = "bububook.cli:app"`; `PATH` has `/app/.venv/bin` | OK |
| `BUBU_HOST=0.0.0.0`, `BUBU_PORT=8787`, `BUBU_DATA_DIR=/data` in the image; compose does not pass the host's `BUBU_PORT` into the container | OK |
| User `bubu` (uid 1000), `/data` created and chowned before `VOLUME`, `USER bubu` last; `/app` owned by root; the app writes only under `/data` (logs go to stdout) | OK |
| Healthcheck uses `python` + `urllib` (both in the image), fails on a non-200 answer | OK |
| Nothing from `data/`, `samples/`, `logs/`, `.env`, `docs/` (so `docs/design-reference/`), `.git/` enters the context; no secret or model name in the image or compose file | OK |
| Compose publishes `127.0.0.1:${BUBU_PORT:-8787}:8787` only; `cap_drop: ALL`, `no-new-privileges`, `init` | OK |

## CRITICAL

None.

## HIGH

None.

## MEDIUM

### M1. README VPS option 2 (private network or VPN) cannot work as written

- File: `README.md:162-163`, with `README.md:149-150` and `docker-compose.yml:17`.
- The README offers "Jaringan pribadi atau VPN (misalnya WireGuard)" as one of three ways to
  reach the app, and says devices on that network can reach BubuBook. But compose publishes
  on `127.0.0.1` only, the README forbids changing that, and there is no setting for the
  publish address. A device on the VPN gets "connection refused". The option gives no step
  that makes it work, so it is an invented instruction.
- Fix: either remove option 2, or make it real: add a publish address variable, e.g.
  `"${BUBU_PUBLISH_ADDR:-127.0.0.1}:${BUBU_PORT:-8787}:8787"`, document setting it to the
  VPN interface address of the VPS (never `0.0.0.0`), extend `test_packaging.py` to accept
  only that form, and repeat the no-login warning there.

### M2. No Host header check: a web page can read the whole database through `GET /api/backup` (DNS rebinding)

- File: `backend/bububook/main.py:105-109` (no host validation), `backend/bububook/api/backup.py:15`.
- Verified: a request to the local app with `Host: evil.example:18931` returns 200 and the
  full SQLite file. The app has no login and accepts any Host, so a site the user visits can
  rebind its own name to 127.0.0.1 and then read same-origin `GET /api/backup` (and every
  other API route) from the browser. The weakness is older than this phase, but this phase
  adds a single GET that hands over everything, and is the phase that packages the app for
  a VPS. PRD 8: user data stays on the machine.
- Fix: add Starlette's `TrustedHostMiddleware` with `localhost`, `127.0.0.1`, `[::1]` as
  the default, plus a `BUBU_ALLOWED_HOSTS` setting for a reverse proxy name (documented in
  README and `.env.example`, passed through in compose). Add a test that a foreign Host gets
  400 on `/api/backup`.

### M3. The Docker restore command is documented but never run, and the check script does not cover it

- File: `README.md:319-323`, `scripts/docker-check.sh:76-87`.
- `docker compose run --rm --no-deps -T bububook sh -c 'cat > /data/bububook.db' < file` is
  the only restore path for a VPS user and has never been executed (the report says so).
  `docker-check.sh` downloads a backup and throws it away; it never restores one.
- Fix: in `docker-check.sh`, keep the downloaded backup, create a second record, run the
  exact README restore sequence (`stop`, the `run ... cat >` line, `up -d`), and assert that
  the first record is there and the second is gone. Then the README command is proven by CI.

### M4. Node.js version stated in README and CONTRIBUTING is wrong for the locked dependencies

- File: `README.md:44-45`, `CONTRIBUTING.md:16`.
- Both say "Node.js 22 (22.13 and up), 24, or 26". The locked packages require more:
  `react-router 8.5.2` needs `>=22.22.0`, `jsdom 31.0.1` needs `^22.22.2 || ^24.15.0 ||
  >=26.0.0`, `vitest 5.1.1` needs `^22.12.0 || ^24.0.0 || >=26.0.0`. Node 22.13 to 22.21 and
  24.0 to 24.14 are outside the supported range of a runtime dependency and of the test
  tools.
- Fix: write "Node.js 22.22.2 or newer in the 22 line, 24.15 or newer in the 24 line, or
  26", and add the same range as `engines.node` in `frontend/package.json` so `npm ci`
  reports a mismatch.

### M5. Tests for the backup and the packaging are thin in the places that matter

- File: `backend/tests/test_backup.py:73-82`, `backend/tests/test_packaging.py:22-38`.
- (a) "Fails cleanly on another database" is tested only on the service function with a
  swapped `engine.dialect`; nothing asserts the HTTP answer (400 with the Indonesian
  message) or that the endpoint removes the staging file when `write_backup` raises
  (`api/backup.py:25-29`). The `isinstance(source, sqlite3.Connection)` branch
  (`services/backup.py:28-29`) has no test.
- (b) No test takes a backup while a write transaction is open, which is the whole reason
  the SQLite backup API was chosen (it does work: checked by hand, see above).
- (c) The file name date is not asserted although `today` is pinned.
- (d) `test_packaging.py` compares `.dockerignore` lines as literal strings, so a glob that
  excludes a copied path (for example `front*/` or `*.md`) would pass the test and break
  the build.
- Fix: add an API test that overrides the engine dialect and expects 400 and an empty
  `pending/`; a test with a second `sqlite3` connection in `BEGIN IMMEDIATE` during the
  download; assert `bububook-cadangan-2026-11-..` exactly; in the packaging test, match each
  COPY source against every ignore pattern with `fnmatch` (including the `!` exception).

## LOW

### L1. Restore instructions ignore a leftover rollback journal

- File: `README.md:305-311`, `README.md:319-323`, `frontend/src/i18n/id.ts:672`.
- If the app was killed in the middle of a write, `bububook.db-journal` stays in the data
  folder. Overwriting only `bububook.db` makes SQLite apply that old journal to the restored
  file on the next start, which damages it.
- Fix: tell the user to delete `bububook.db-journal` if it exists (laptop), and use
  `sh -c 'rm -f /data/bububook.db-journal; cat > /data/bububook.db'` for Docker.

### L2. Two README command blocks fail in Windows PowerShell 5.1

- File: `README.md:98-103` ("Memperbarui": `cd frontend && npm ci && ...` and `.venv/bin/`;
  `&&` is a parser error in Windows PowerShell 5.1), `README.md:288` (`curl -o ...`: `curl`
  is an alias of `Invoke-WebRequest` there, and `-o` is ambiguous).
- Fix: add a PowerShell variant of the update block (one command per line, `.venv\Scripts\`)
  and write `curl.exe -o ...` for Windows.

### L3. `santai` is documented as a message key but is never used

- File: `README.md:491`; code `backend/bububook/services/mood.py:649-658` (only the
  expression keys `senang`, `sedih`, `marah`, `peduli`, `waspada` are looked up);
  `mascots/bubu/manifest.json:35`.
- Fix: remove `santai` from the list of message keys in the README (keep it as an asset
  key), or show the line in the empty states.

### L4. `.dockerignore` keeps only a root-level `.env` out

- File: `.dockerignore:11-13`.
- `.env` and `.env.*` match the context root only. A `frontend/.env.local` (ignored by Git,
  read by Vite) would be copied by `COPY frontend/ ./` and its `VITE_` values baked into the
  bundle.
- Fix: `**/.env`, `**/.env.*`, `!**/.env.example`.

### L5. `docker-check.sh` replaces the image tag of a real install and leaves the image behind

- File: `scripts/docker-check.sh:5-7` and `:26-28`, `docker-compose.yml:11`.
- The script claims a running BubuBook "is never touched" and that everything it creates is
  removed, but the throwaway project builds the same tag `bububook:local`, so the next
  `docker compose up -d` of the real install recreates its container from the test build,
  and `down --volumes` does not remove the image.
- Fix: `image: ${BUBU_IMAGE:-bububook:local}` in compose, `export BUBU_IMAGE=bububook-check:local`
  in the script, and `down --volumes --rmi local` in `cleanup`.

### L6. The CI `docker` job has no time limit and has never run

- File: `.github/workflows/ci.yml:41-50`.
- Fix: add `timeout-minutes: 20`. Note for the owner: CI builds with Node 22, the image with
  Node 24, development used Node 26; all are inside the supported ranges only at recent
  patch levels (see M4).

### L7. "status harus healthy" right after `up`, and a silent restart loop

- File: `README.md:121-123`, `docker-compose.yml:12`.
- For up to about 30 seconds `docker compose ps` shows `health: starting`. With a provider
  set and no `BUBU_AI_MODEL` the app exits on purpose and `restart: unless-stopped` loops.
- Fix: say "after about half a minute", and add one line: if the status is `restarting`,
  read `docker compose logs`.

### L8. Ollama notes for Docker are incomplete

- File: `README.md:197`, `README.md:250`.
- On a Linux VPS an Ollama that listens on `127.0.0.1` is not reachable through
  `host.docker.internal`. "Dengan Ollama, data tidak keluar dari mesinmu sama sekali" is
  true only when `OLLAMA_BASE_URL` points at the same machine.
- Fix: add both conditions in one sentence each.

### L9. "sumber terbuka" without a license

- File: `README.md:3`, `README.md:515-516`.
- The wording follows the PRD and no license is named (no LICENSE file, no license claim:
  good), but code without a license is not open source in the usual sense.
- Fix: until the owner decides, write "kode sumbernya terbuka untuk dibaca; lisensi belum
  ditentukan", or leave as is on the owner's word.

### L10. Body limit answers every oversized or malformed request with the upload message

- File: `backend/bububook/core/limits.py:12`, `:25-30`.
- A JSON request with a bad `Content-Length` gets 413 "Berkas terlalu besar. Batasnya 25 MB."
- Fix: 400 for a Content-Length that is not a number; keep 413 for the size.

## Checked, no finding

- Docs language and scope: `README.md` is Bahasa Indonesia and covers laptop install, VPS
  install, parser plugins, mascot packs; `CONTRIBUTING.md` is English. All npm scripts,
  backend commands, paths, and test file names named in `CONTRIBUTING.md` exist; the Vite
  proxy is `:5173` to `:8787`; `render_as_batch=True` is in `backend/alembic/env.py`;
  `conftest.py` blocks outbound connections.
- Security of the packaging: 127.0.0.1 publish by default with no wider switch; the README
  warns about the missing login at the top and in the VPS section; non-root container; no
  secret in the image; `.env` is not tracked (only `.env.example`).
- Backup: made with the SQLite backup API on a pooled driver connection (not a file copy),
  written under `data/pending/` with the staging prefix and a random name, removed after
  sending and at the next start; contains only the database; no parameters; refused with a
  `DomainError` (400) when the dialect is not SQLite, before any file is created. The API
  key lives in the environment, not in the database.
- Privacy: nothing new leaves the machine; the new code logs nothing; the access log shows
  paths only.
- No invented statement format (no plugin shipped, README repeats the real-sample rule).
  `content/links.json` URLs are empty; no handle or URL anywhere. README and CONTRIBUTING
  carry the credit line "Metode 3 Warna Uang oleh Coach Ferra Trisiana" and otherwise name
  the coach only to describe the Tips Keuangan shortcuts, as the PRD does; no content is
  attributed to her. No LICENSE file.
- PostgreSQL: the phase adds no SQL. Money math: not touched in this phase.
- CI: the `verify` job installs with `uv sync --locked` and `npm ci` and runs
  `scripts/verify.sh`, as documented; `uv.lock` matches `pyproject.toml`.
- PRD: one command to start (`bububook start`, or `docker compose up -d --build`), data in
  one folder or one volume, runs offline (the image needs the network only to build).

VERDICT: PASS
