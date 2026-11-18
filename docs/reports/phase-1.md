# Phase 1 report: Data model

Branch `phase-1`. Scope: build spec section 10, Phase 1 only ("Models, Alembic migration,
seed categories, default strategy, and funds, CRUD for accounts and categories").

## Starting state

A previous session had left Phase 1 work uncommitted and without tests. It was reviewed file
by file and kept: the models, migration, seed, services, schemas, and routers were sound. This
session fixed the one test the earlier changes had broken (`test_settings.py::test_defaults`),
wrote the test suite, added an isort setting, updated the docs, and committed everything.

## What was built

- **Models** (`backend/bububook/models/tables.py`, `enums.py`): all 13 tables of build spec
  section 6, each with `id`, `created_at`, `updated_at`. Money is `BigInteger` rupiah, percents
  are integer basis points, enums are stored as strings, timestamps are UTC. Unique:
  `import_files.sha256`, `transactions.dedup_hash`, `daily_checkins.date`, `settings.key`,
  `(funds.strategy_id, key)`, `(income_allocations.transaction_id, fund_key)`. Indexes on
  transaction date and type, and fund and date, for the later dashboard queries.
- **Database core** (`core/db.py`): engine and session factory, naming convention for
  constraints, a UTC datetime type, SQLite foreign keys switched on at connect (connection
  setup only; no SQLite-specific query SQL), `get_session` FastAPI dependency.
- **Migration** (`alembic.ini`, `backend/alembic/`, revision `0001`): creates the whole schema;
  has a working downgrade. `core/migrations.py` runs it from inside the app, so the app
  upgrades the database on every start. `alembic upgrade head` from the repo root also works
  and takes the database location from `BUBU_DATA_DIR`.
- **Seed** (`services/seed.py`, `services/strategy_templates.py`): on first run, the
  `tiga_warna_uang` strategy with funds Emas 10% (first), Merah 60%, Biru 20%, Hijau 10% in
  the design palette colors, plus 53 two-level default categories (expense categories mapped
  to a fund, income, transfer, and the fallback `Lainnya`). Templates `sederhana`,
  `kejar_tabungan`, `lunasi_utang` are defined as data. Seeding is idempotent and never
  brings back rows the user deleted.
- **API**: `GET/POST /api/accounts`, `GET/PATCH/DELETE /api/accounts/{id}`,
  `GET/POST /api/categories` (optional `?kind=`), `GET/PATCH/DELETE /api/categories/{id}`.
  Account numbers are masked before storage. Categories are limited to two levels, sibling
  names are unique, an expense category must map to a fund of the active strategy, and rows
  still in use cannot be deleted (409). Error messages are in Bahasa Indonesia.
- **Phase 0 review fixes** (small, in files changed anyway): M1 `/api/docs` is off, the
  schema stays at `/api/openapi.json`; M2 a relative `BUBU_DATA_DIR` and `.env` are resolved
  against the repo root, and `start` prints the data folder; L1 tests clear `BUBU_*` from the
  environment.
- **Dependencies added**: `sqlalchemy`, `alembic` (both install on Python 3.14; lock updated).

## Acceptance checks

| Check | Result | Evidence |
|---|---|---|
| Migration runs on a fresh DB | PASS | `test_migrations.py`: upgrade creates all 13 tables, no drift between migration and models (`compare_metadata` is empty), repeat upgrade is safe, downgrade to base and back works, the `alembic` command line upgrades a fresh database. Also run by hand: `alembic upgrade head`, `alembic current` (`0001 (head)`), `alembic check` (no new operations) on a scratch folder. |
| Tests cover seed | PASS | `test_seed.py` (11 tests): default strategy and funds, 100% totals of every template, categories of every kind, fund mapping, two levels, idempotence, deleted rows stay deleted, app start migrates and seeds once. |
| Tests cover CRUD | PASS | `test_accounts_api.py` (11 tests) and `test_categories_api.py` (18 tests): create, read, list, update, delete, validation, 404, 409. |

Model behavior is covered by `test_models.py` (16 tests): defaults, UTC timestamps, enum
storage, unique constraints, foreign keys, amounts above 32 bits, JSON round trip.

## Verify output (`bash scripts/verify.sh`)

Exit code 0, `VERIFY OK: all checks passed`.

- backend: ruff check PASS, ruff format --check PASS, mypy PASS (42 files),
  pytest PASS (82 passed, 1 warning: Starlette deprecation of httpx in the test client)
- frontend: eslint PASS, prettier --check PASS, typecheck PASS, vitest PASS (3 tests), build PASS

`scripts/verify.sh` did not need a change: the new tests run under the existing pytest step.

## Skipped or uncertain

- PostgreSQL: the schema uses portable SQLAlchemy types only, but it has not been run against
  a real PostgreSQL server (none on this machine, and no Docker).
- `bububook start` was not started as a live server in this phase; start-up (migrate, seed,
  serve) is exercised through the FastAPI test client with the real lifespan.
- Strategy endpoints (`/strategies`, `/strategy-templates`), versioning, and the 2 to 8 funds
  and 100% validation belong to Phase 4. Phase 1 only seeds the default and defines the templates.
- The default category list is the builder's own generic list; the owner may want to adjust it.
- Deleting the fallback category `Lainnya` is allowed while it is unused; Phase 3 must handle
  its absence or protect it.
- The seed flags live in the `settings` table (`seed.strategy`, `seed.categories`); the later
  `GET/PUT /settings` endpoint should hide keys with the `seed.` prefix.
- Phase 0 review findings M3 and L2 to L13 are still open.
- New assumptions are appended to `docs/ASSUMPTIONS.md` (lines starting with "Phase 1:").
