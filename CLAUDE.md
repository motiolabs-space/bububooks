# BubuBook: conventions and commands

Local-first personal finance app. FastAPI backend, React frontend, one process in
production. Read `docs/PRD.md` (behavior), `docs/BUBUBOOK_BUILD.md` (stack, data
model, phases), `docs/DECISIONS.md`, `docs/KICKOFF.md`, `docs/ASSUMPTIONS.md`, and
`docs/DESIGN_NOTES.md` (visuals) before working. The PRD wins on behavior.

## Layout

- `backend/bububook/`: `api/` routers, `core/` settings and logging, `models/`,
  `schemas/`, `services/`, `parsers/`, `ai/`, `cli.py`, `main.py` (app factory)
- `backend/tests/`: pytest
- `backend/alembic/`: migrations (from Phase 1)
- `frontend/src/`: `pages/`, `components/`, `mascot/`, `api/`, `i18n/id.ts`
- `content/links.json`: Tips Keuangan channel shortcuts (`BUBU_CONTENT_DIR` moves the folder)
- `content/addons.json`: the catalog of the Add-on page (`/addon`, `pages/Addon.tsx`), same folder
- `mascots/bubu/`: the default mascot pack (`manifest.json` + artwork);
  `mascots/README.md`: the asset guide for pack makers
- `data/`, `samples/`: gitignored user data. Never read, print, or commit them.
  `data/` holds `bububook.db`, `inbox/` and `rekening/` (both watched), `pending/` (uploads being read and
  files waiting for a column mapping), `processed/`, `failed/`.
- `scripts/verify.sh`: every lint and test command; keep it current.
- `scripts/make-release.sh`: builds `release/BubuBook-<version>.zip` (gitignored) for
  people who install without Git and Node.js: the tracked runtime files of the last
  commit (`RELEASE_PATHS`) plus the built `frontend/dist`.
- `Pasang BubuBook.bat`, `Jalankan BubuBook.bat`, `Hentikan BubuBook.bat` (Windows) and
  `pasang.sh`, `jalankan.sh`: the installer and launcher inside that zip; `Petunjuk-BubuBook.pdf` is the user guide
  (source `docs/petunjuk/petunjuk.html`, printed to PDF with a headless browser); `README.txt`
  is its short guide. When the computer has no Python 3.12+, the Windows installer downloads
  a pinned, checksummed uv into `.tools/` and lets it fetch a private Python into `.python/`
  (both gitignored, nothing system-wide); Node.js is never needed, the zip holds the built
  frontend. Batch files stay ASCII. The installer never touches `data/`.
- `scripts/docker-check.sh`: builds and starts the container in a throwaway Compose
  project and checks it (needs Docker and network; not part of verify).
- `docker-compose.vpn.yml`: optional override that also publishes on the private address
  in `BUBU_VPN_ADDR` (no default, so it can never mean every interface).
- `Dockerfile`, `docker-compose.yml`, `.dockerignore`: one container, one process, port
  8787 published on `127.0.0.1` only, data in the volume at `/data`, non-root user.
- `README.md` (Bahasa Indonesia, users) and `CONTRIBUTING.md` (English, contributors).
- `pyproject.toml` and `uv.lock` are at the repo root; the venv is `.venv/`.

## Commands

Tools run from the project venv (`.venv/Scripts/` on Windows, `.venv/bin/` elsewhere).
Nothing is installed globally.

```bash
python -m venv .venv && .venv/Scripts/python -m pip install uv   # once
.venv/Scripts/uv sync                  # install backend dependencies
.venv/Scripts/uv run pytest            # backend tests
.venv/Scripts/ruff check . && .venv/Scripts/ruff format .        # lint, format
.venv/Scripts/mypy                     # type check
.venv/Scripts/bububook start           # serve API + built frontend on :8787
.venv/Scripts/bububook import [PATH]   # import a file or folder; no PATH: data/inbox
.venv/Scripts/bububook categorize [--all] [--no-ai]   # categorize existing transactions
.venv/Scripts/bububook doctor          # environment check
.venv/Scripts/alembic upgrade head     # migrate by hand (the app also does it on start)
.venv/Scripts/alembic revision --autogenerate -m "describe the change"   # new migration

cd frontend
npm install
npm run dev          # Vite dev server, proxies /api to :8787
npm run build        # output in frontend/dist, served by FastAPI
npm run lint && npm run format:check && npm run typecheck && npm test

bash scripts/verify.sh                 # everything; must pass before a phase is done

docker compose config                  # validate the compose file (no daemon needed)
docker compose up -d --build           # build and run the container on 127.0.0.1:8787
bash scripts/docker-check.sh           # container acceptance check (needs the daemon)
bash scripts/make-release.sh           # release zip for the double-click install
```

## Conventions

- UI copy in Bahasa Indonesia; all frontend strings live in `frontend/src/i18n/id.ts`.
  Rules, categories, and the Pos Dana of a category are managed on
  `pages/KategoriAturan.tsx` (`/kategori`); it shows the backend's own message when a
  rule or a change is refused.
  Code, comments, commits, and contributor docs in English.
- Conventional commits (`feat:`, `fix:`, `docs:`, `chore:`, `test:`).
- Money is integer rupiah, displayed as `Rp1.250.000`. Percentages are basis points.
- SQLAlchemy features that work on both SQLite and PostgreSQL only. No raw SQLite SQL.
- Models live in `backend/bububook/models/tables.py`; every schema change needs an Alembic
  migration (`backend/tests/test_migrations.py` fails on drift). Enums are stored as strings.
  Migrations run through `core/migrations.migration_connection`: one transaction for the
  whole run (schema changes included), foreign keys off inside it and checked before the
  commit, so a batch migration may rebuild a table. CHECK constraints are not compared by
  autogenerate: name them in the model and in the migration (`test_migrations.py` compares).
  The database URL comes from `Settings.database_url`, nowhere else.
- Services raise `services/errors.py` errors with a Bahasa Indonesia message; `main.py` turns
  them into `{"detail": ...}` responses. Routers stay thin.
- Every numeric id in a URL is `api/deps.PathId` (1 to 2.147.483.647), and an id in a
  request body is `schemas/imports.DbId`: a number no database integer can hold is a
  422, never a 500 (`tests/test_id_bounds.py` walks the OpenAPI schema).
- Names are compared with `services/names.name_key` (NFKC, casefold, single spaces) in
  Python, never with SQL `lower()`: SQLite folds ASCII only and PostgreSQL folds by
  locale, so the same two names would clash on one database and not on the other.
- A relative `BUBU_DATA_DIR` is resolved against the repo root, not the working directory.
- The access log never holds a query string (`core/logging.protect_access_log`, called by
  `create_app`); typed text belongs in the query or the body, never in a URL path.
  `core/logging.quiet_dropped_connections` (also called by `create_app`) turns the one
  asyncio record of a client that dropped its connection into an INFO line; every other
  asyncio error keeps its level and traceback.
- `bububook start --host/--port` writes the value to `BUBU_HOST`/`BUBU_PORT` before the
  app is built, so `Settings` (and Pengaturan) hold the address really in use.
- Never log raw statement contents. Only date, amount, and description go to an AI
  provider, with account numbers masked. The app must work with `BUBU_AI_PROVIDER=none`.
- Never invent statement formats: source-specific parsers need a real file in `samples/`.
  A plugin is a module in `backend/bububook/parsers/plugins/` with a `PARSERS` list of
  `StatementParser` objects (`parsers/base.py`); plugins are asked before the generic
  importers. None ships yet.
- Imports go through `services/imports.py` (`import_path`), one at a time. It owns the
  file it is given and moves it, so pass an inbox file or a `stage_copy`. Log lines carry
  the import id, status, and counts only: no file names, no descriptions, no exception
  text. Parser errors shown to the user are `ParseError` with a Bahasa Indonesia message.
  Rows left out are counted with their reason (`ParsedTable.skipped_dates`,
  `skipped_amounts`) and reported the same way on the direct path and after a confirmed
  mapping: `skipped_count`, `skipped_date_count`, `skipped_amount_count` in the API, the
  result card and the history on Impor, and the count in the log line.
- The CSV and XLSX readers stop with a `ParseError` above `MAX_GRID_ROWS` (200.000),
  `MAX_GRID_COLUMNS` (200), or `MAX_GRID_CELLS` (`parsers/generic_csv.py`). Rows an AI
  reads from a PDF go through `parsers.pdf_text.verify_rows`: the amount and the day
  and month must stand on the same candidate line; a line without a readable date keeps
  its row, and every AI-read import stays `needs_review`.
- The statements folder is `Settings.statements_dir` (`data/rekening/`, inside the data
  folder on purpose: the Docker volume and the "never commit" rule cover it). The watcher
  (`services/watcher.py`) watches it with its subfolders next to the inbox; files come
  from `imports.watched_files`, and `imports.statement_account_id` gives the account
  whose name (`name_key`) is the first subfolder, never creating one. Folders that start
  with a dot are skipped (`imports.in_hidden_folder`). `scripts/e2e/s5_rekening.py`
  drives it against a real instance.
- Every transaction needs a `dedup_hash` from `services/imports.compute_dedup_hash`.
- Categorization lives in `services/categorize.py`: user rules (`rules` table), built-in
  keywords (`services/keyword_rules.py`, generic Indonesian words only), AI in batches of
  at most 50, then the fallback category. `categorized_by` empty means "nothing matched
  yet" and the row is retried by the next run; `user` rows are never changed, and
  neither is a scope the user set (`scope_set_by_user`). A regex rule goes through
  `compile_rule_pattern`, which refuses patterns that can backtrack without end. A category
  must fit the direction of the money (`ai.base.kind_fits`).
- The two fallback categories (money out, money in) are recognised by the ids recorded in
  the settings `category.fallback.expense` / `.income` (`services/fallbacks.py`), never by
  their name: the user may rename them, and may not delete them or make them a
  subcategory. `seed_database` calls `ensure_fallback_categories` at every start, so a
  book is never without them.
- A `pemasukan` or `pengeluaran` recorded by hand without a category goes through
  `categorize.categorize_one` before its commit (rules, keywords, AI for that one row,
  fallback), then `refresh_transaction`. It never starts a run over the other rows.
- AI providers live in `backend/bububook/ai/` and subclass `JsonChatProvider`
  (`complete(system, user) -> str`); `build_provider(settings)` picks one and raises
  `AIConfigError` when the settings cannot work. Never hard-code a model name: it comes
  from `BUBU_AI_MODEL`. All data sent out is shaped in `ai/base.py` and masked by
  `ai/privacy.py`; a PDF is sent only as `parsers.pdf_text.candidate_lines`. Provider
  errors are `AIError` with a Bahasa Indonesia message and no provider text in it.
- AI tests use mocked HTTP only (`httpx2.MockTransport`, or `FakeExtractor` from
  `tests/import_fixtures.py`). `conftest.py` blocks every connection that leaves this
  machine. The suite must pass with `BUBU_AI_PROVIDER=none`.
- Money math lives in `services/money.py`: integer rupiah, integer basis points, never a
  float. `split_amount` floors each share and gives the remainder to the first fund.
  API money fields are strict integers (`schemas/strategies.py`: `Rupiah`, `BasisPoints`).
- Percentages on screen: the backend computes basis points, the frontend prints them with
  `lib/money.formatPercent` and never rounds again. A share of money (`money.share_bp`)
  is rounded half up to a basis point (two thirds is 66,67%). The progress of a plan is
  floored, so that a milestone never shows before it is reached.
- Strategy versions: `services/strategies.py` (`load_timeline`, `Timeline.at(date)`,
  `resolve_fund`), saving and reset in `services/strategy_changes.py`. Never edit a
  version in place; `save_strategy` adds a row and applies it from `effective_from`.
  A fund key means something only inside one version. For a date in an earlier version
  use `Timeline.expense_fund` / `category_key` (reads `strategy.catmap.<id>`, the category
  keys recorded when that version was replaced) and `Timeline.translate` (key maps
  between two versions); never resolve a current key directly against an old version.
- A change for a coming month is scheduled, not saved as a version: the request waits in
  the `strategy.scheduled` setting and `strategy_changes.apply_due(session, today)` turns
  it into a version when its month comes (every API request through the router
  dependency, the start of the app, and `import_path` call it). So the timeline never
  holds a future version and `get_active_strategy` is always the one in force today.
  One scheduled change at most: any save or reset replaces it.
- The ledger (`services/ledger.py`) keeps `income_allocations` and `transactions.fund_id`
  right. Any code that creates a transaction or changes its amount, date, type, or
  category must call `refresh_transaction` (one row) or `sync_ledger` (bulk, fills only
  what is missing). `sync_ledger` runs at start, after an import, after categorization.
- Aggregates (`services/funds.py`, `services/dashboard.py`) are SQL sums over date
  ranges. No per-row Python loop, no `strftime`: `test_dashboard.py` seeds 50.000 rows
  and fails when the dashboard takes more than a second.
- Endpoints that depend on the current day take `TodayDep` (`api/deps.py`); tests pin it
  with `tests/ledger_fixtures.pin_today`. Services take `today` as an argument.
- A day with a record is a row in `daily_checkins` (`services/checkins.py`). Code that
  lets the user add transactions calls `checkins.mark_recorded(session, today)` before
  its commit; the date on the transaction never counts. Edits are not records.
  With no request behind it (watcher, CLI) the day is `checkins.current_day()`.
- The mood engine is `services/mood.py` (`read_mood` for the API, `compute_mood` without
  the snapshot). It never reads the clock, and its texts are the mascot's own voice with
  `{nama}` for the pack name: warm, funny, never shaming. Darurat transactions must stay
  out of every Disiplin penalty (`test_mood.py` checks it).
- Mascot packs (character packs) live in `mascots/<id>/` (`BUBU_MASCOTS_DIR` moves the
  folder) and are read by `services/mascots.py`; the manifest format and the resolution
  rule are in that module's docstring, the guide for asset makers is `mascots/README.md`
  (Bahasa Indonesia; keep its slot table in step with the code). Every place the
  character appears is a slot of `mascots.SLOTS`, the one catalog: a new place needs a
  slot there with a fallback, its texts in `id.karakter.slots`, and a row in that guide.
  Fallbacks chain and end in a mood. A slot plays an animation (`animations` in the
  manifest, `.webm`/`.mp4`, at most `MAX_ANIMATION_BYTES`) only from the key that won,
  never from a key further along the chain; `avatar` plays none. Only files named in a
  manifest are served. Keep the format open: three mood pictures are all a pack needs.
- Fixed UI copy that names the character is written with the default name in
  `i18n/id.ts` and shown through `useSay()` (`mascot/MascotContext.tsx`), which puts in
  the name of the active pack (`mascot/name.ts`); "BubuBook" is the product and stays.
  `mascot/name.test.tsx` renders the pages with another pack and fails on a leftover.
- The frontend draws the character only through `MascotImage` (`mascot/MascotContext.tsx`)
  with a `slot`: it plays the clip unless the user asks for reduced motion, and marks
  the art of a `"transparent": true` pack with `mascot-clear` so that the multiply blend
  and the round crops of `index.css` do not apply. The packs and their slots are shown on
  `pages/Karakter.tsx` (`/karakter`).
- Never invent channel URLs or handles, and never write content under Coach Ferra
  Trisiana's name.
- The Add-on page (`/addon`) is a catalog, not a shop: `services/addons.py` reads
  `content/addons.json` and `GET /api/addons` gives each entry a status. The seven keys
  and their groups are fixed in `addons.KINDS`; the file only lists them and carries
  `url`, `partner`, and `note` (bounded, never a title or description: those are the
  app's own words in `id.addon.items`). `available` is a page of this app (`route`),
  `link` an http(s) address the owner filled in, `soon` nothing configured. Never ship a
  URL, partner name, price, rate, or product claim in the file or in `id.ts`, and never
  fake a purchase, an account, or a cloud state: a `soon` card has no button. A new
  entry needs a kind in `KINDS`, its texts in `id.addon.items`, and a row in
  `content/README.md`.
- No LICENSE file until `docs/DECISIONS.md` names one.
- Tests live next to the work: pytest in `backend/tests/`, Vitest as `*.test.tsx`.
  The `client`, `app_settings`, `engine`, and `session` fixtures start from a copy of a
  template database that `conftest.py` migrates and seeds once per run; a test of the
  migrations or of the first start uses its own engine or `create_app(settings)`.
  Tests use synthetic fixtures and `tmp_path`, never `data/` or `samples/`.
- Backup: `GET /api/backup` (`services/backup.py`) copies the database with the SQLite
  backup API of the driver connection, into `data/pending/` under the staging prefix,
  and removes the copy after sending. No SQL, and never a shared temp folder.
- `core/hosts.HostCheckMiddleware` serves a request only when its `Host` is `localhost`,
  `127.0.0.1`, `[::1]`, the address in `BUBU_HOST` (unless that is `0.0.0.0`), or a name
  in `BUBU_ALLOWED_HOSTS` (comma separated; `*` allows all). Any other host gets 400, and
  a non-GET request with an `Origin` from a host that is not allowed gets 403. This is
  the protection against DNS rebinding; never add a name to the default list. Tests
  build their client with `tests/local_client.local_client` (base URL `127.0.0.1`),
  because Starlette's default host `testserver` is refused.
- `core/limits.BodyLimitMiddleware` refuses a request whose Content-Length is above the
  upload limit before the body is read. The app has no login: the default bind stays
  `127.0.0.1`, and the compose file must never publish on `0.0.0.0`.
- Packaging: the image installs the project in place (editable) because the app finds
  `backend/alembic`, `frontend/dist`, `content/`, and `mascots/` relative to the repo
  root (`core/settings.REPO_ROOT`). A new top-level folder the app reads at runtime
  needs a `COPY` in the `Dockerfile`; `tests/test_packaging.py` checks the COPY paths,
  the `.dockerignore`, the compose port, and that `uv.lock` matches `pyproject.toml`.
- A new top-level folder or file the app needs at runtime also goes into `RELEASE_PATHS`
  of `scripts/make-release.sh`; the installers pin the same `uv` version as the
  `Dockerfile` (`tests/test_packaging.py` checks both).
- Every command or path written in `README.md` or `CONTRIBUTING.md` must be real: run
  it or check it against the code before writing it down.
- New dependency: add it to `pyproject.toml` or `frontend/package.json`, run
  `.venv/Scripts/uv lock` and sync, and commit the lock file. Log workarounds in `docs/ASSUMPTIONS.md` (append one line).
- Do not run anything inside `docs/design-reference/`.
