# Review: Phase 1 (Data model)

Branch `phase-1`, range `phase-0-done..HEAD` (5 commits, 37 files). Reviewed against
`docs/PRD.md` and `docs/BUBUBOOK_BUILD.md` (sections 6, 7.3, 8, and 10 Phase 1).

## What was run

- `bash scripts/verify.sh`: exit 0, `VERIFY OK`. Backend: ruff, ruff format, mypy pass; pytest
  82 passed, 1 warning. Frontend: eslint, prettier, typecheck, vitest (3), build pass.
- By hand on a scratch folder with a space in its path (`BUBU_DATA_DIR` set):
  `alembic upgrade head`, `alembic current` (`0001 (head)`), `alembic check` (no new
  operations), `alembic downgrade base`, `alembic upgrade head --sql` (13 tables plus
  `alembic_version`).
- A probe script through the FastAPI test client with the real lifespan on a fresh database:
  seed contents, account masking, category rules, error paths. Results are cited below.
- Not run: anything against a real PostgreSQL server (none on this machine). PostgreSQL
  findings below come from reading the code, not from execution.

## Acceptance items

| Item | Result | How it was checked |
|---|---|---|
| Migration runs on a fresh DB | PASS | Alembic command line by hand, and `test_migrations.py` (upgrade, drift check, repeat, downgrade and back). |
| Tests cover seed | PASS | `test_seed.py`, 11 tests. Seeded rows confirmed by hand: `emas` 1000 (sort 0), `merah` 6000, `biru` 2000, `hijau` 1000, total 10000, `template_key` `tiga_warna_uang`, 53 categories. |
| Tests cover CRUD | PASS | `test_accounts_api.py` (11), `test_categories_api.py` (18). Gaps listed under MEDIUM and LOW. |

Other checks requested:

- Data leaving the machine: none. No HTTP client is imported in `backend/bububook`; `/api/docs`
  (CDN scripts) is off.
- Logging raw statement contents: none. Phase 1 adds no log statements.
- Invented statement formats or channel URLs: none. No parser and no URL was added.
- Content attributed to Coach Ferra Trisiana: none invented. The strategy uses the PRD numbers
  and names only; the default category list is stated as the builder's own in
  `docs/ASSUMPTIONS.md`.
- Money: every amount column is `BigInteger`, percents are integer basis points, all four
  templates total exactly 10000 (tested). Split rounding and the 100% rule on save are
  Phase 4 and were not judged.

## CRITICAL

None.

## HIGH

None.

## MEDIUM

### M1. An id outside the integer range returns HTTP 500
- File: `backend/bububook/api/categories.py` lines 31, 36, 41; `backend/bububook/api/accounts.py`
  lines 29, 34, 39.
- Seen: `GET /api/categories/99999999999999999999` returns `500 Internal Server Error`
  (`OverflowError: Python int too large to convert to SQLite INTEGER`). On PostgreSQL the
  limit is lower: `id` is a 32-bit `INTEGER`, so any id above 2147483647 would raise there
  while SQLite answers 404 (read from the code, not run).
- Fix: declare the path parameters as `Annotated[int, Path(ge=1, le=2_147_483_647)]` in both
  routers, and add a test that a huge id gives 422 or 404, not 500. Apply the same bound to
  `parent_id` in `schemas/categories.py` lines 21 and 34.

### M2. Case-insensitive name check behaves differently on SQLite and PostgreSQL
- File: `backend/bububook/services/categories.py` lines 53 to 55 (`_check_name_is_free`).
- Seen: `École` then `ÉCOLE` (same kind, same level) are both accepted with 201 on SQLite,
  because SQLite `lower()` only folds ASCII while Python `name.lower()` folds Unicode.
  PostgreSQL `lower()` folds Unicode, so the same request would give 409 there.
- Fix: do not fold in SQL. Load the sibling names (`parent_id` and `kind` filter only) and
  compare with `str.casefold()` in Python; the list is small. Add a test with a non-ASCII name.

### M3. Changing the fund of a parent category leaves its subcategories on the old fund
- File: `backend/bububook/services/categories.py` lines 122 to 123 (`update_category`).
- Seen: `PATCH` of `Makanan & Minuman` to `fund_key: "biru"` returns 200, and its child
  `Belanja Dapur` still has `merah`. Create-time inheritance (line 90) suggests children follow
  the parent, but an update silently splits them. The PRD says each expense category maps to
  one Pos Dana, so the spending of one visible group would reduce two funds without the user
  having asked for that. No test covers this case.
- Fix: decide the rule and test it. Suggested: when a parent's `fund_key` changes, update the
  children that still had the parent's old fund (children with their own explicit fund stay).
  Record the decision in `docs/ASSUMPTIONS.md`.

### M4. The three alternative templates share no fund key with the seeded categories
- File: `backend/bububook/services/strategy_templates.py` lines 36 to 41 (`_generic_funds`);
  `backend/bububook/services/seed.py` lines 46 to 73 (`EXPENSE_CATEGORIES`).
- All 14 seeded expense groups point to `merah`, `biru`, `hijau`, or `emas`. `sederhana`,
  `kejar_tabungan`, and `lunasi_utang` use `harian`, `simpanan`, `lain`. Build spec section 6
  calls the fund key "stable across strategy versions", and `_resolve_fund_key` (line 78)
  requires a key of the active strategy. As the data stands, picking any other template in
  Phase 4 leaves every expense category pointing at a fund that does not exist.
- Fix: either store a per-template mapping from the default keys (for example
  `merah -> harian`, `biru -> simpanan`, `hijau -> lain`, `emas -> lain`) next to the
  templates now, or note in `docs/ASSUMPTIONS.md` that Phase 4 must remap `categories.fund_key`
  on a template switch, and add a test for it then.

### M5. No test proves the schema or the queries work on PostgreSQL
- File: `backend/tests/test_migrations.py`, `backend/tests/conftest.py`.
- The report says so openly. No PostgreSQL-only breakage was found by reading (plain types,
  no native enums, `render_as_batch` is safe on PostgreSQL), but M1 and M2 show that behavior
  already differs between the two databases and nothing would catch it.
- Fix: add a cheap guard that needs no server: compile `CreateTable` for every table and the
  service queries with `sqlalchemy.dialects.postgresql.dialect()` in a test, and assert no
  error. Run the real migration against PostgreSQL in Phase 7 when Docker is available.

## LOW

### L1. Account numbers of four digits or fewer are stored unmasked
- File: `backend/bububook/schemas/accounts.py` lines 18 to 29 (`mask_account_number`);
  the behavior is asserted in `backend/tests/test_accounts_api.py` line 46.
- Seen: `"1234"` and `"123"` are stored as typed; `"12345"` becomes `*2345`. "Keep the last 4
  digits" is met, but a short identifier is kept whole.
- Fix: accept it and write it in `docs/ASSUMPTIONS.md`, or always hide at least one digit.

### L2. `parent_id: 0` is silently treated as "no parent"
- File: `backend/bububook/services/categories.py` line 84 (`if data.parent_id`).
- Seen: `POST /api/categories` with `parent_id: 0` returns 201 with a top-level category.
- Fix: use `if data.parent_id is not None`, and `ge=1` on the schema field (see M1).

### L3. A failed migration can leave a half-built SQLite database
- File: `backend/bububook/core/migrations.py` lines 20 to 25; `backend/bububook/core/db.py`
  line 82 (`make_engine`).
- The Python `sqlite3` driver does not open a transaction before DDL in its default mode, so
  `engine.begin()` does not make `CREATE TABLE` statements atomic. If a migration stops half
  way, tables exist without an `alembic_version` row and the next start fails with "table
  already exists". Not seen with the single migration today; it matters from the second one.
- Fix: apply the SQLAlchemy pysqlite recipe in `make_engine` (set
  `dbapi_connection.isolation_level = None` on connect and emit `BEGIN` on the `begin`
  event), and add a test that a migration which raises leaves the schema unchanged.

### L4. The database is fixed to SQLite in two places
- File: `backend/bububook/main.py` line 58; `backend/alembic/env.py` lines 45 and 61.
- Fine for "SQLite now", but the URL is built inline in three spots.
- Fix: add one `Settings.database_url` property and use it in all three, so the later
  PostgreSQL switch is one change.

### L5. No database-level range checks on percent and meter columns
- File: `backend/bububook/models/tables.py` line 112 (`funds.percent`), lines 208 to 209
  (`kenyang`, `disiplin`).
- A negative or above-10000 percent can be stored by any code path that skips the service.
- Fix: add `CheckConstraint("percent >= 0 AND percent <= 10000")` and 0 to 100 checks in the
  next migration (portable on both databases). The per-strategy total stays a service rule.

### L6. Sibling name uniqueness is enforced only in the service
- File: `backend/bububook/services/categories.py` lines 50 to 63.
- Two requests at the same time could both pass the check. Low risk for a single-user app.
- Fix: none needed now; note it, or add a unique index on a stored normalized name later.

### L7. The fallback category `Lainnya` can be deleted
- File: `backend/bububook/services/categories.py` lines 132 to 141 (`delete_category`).
- Seen: `DELETE` returns 204 on a fresh database. Already noted in the phase report.
- Fix: refuse to delete it (409 with a Bahasa Indonesia message), or have Phase 3 recreate it.

### L8. Test gaps
- `backend/tests/test_categories_api.py`: no test for M1, M2, M3, or L2; no test that an
  account `name` or `institution` is left as typed (a full number typed there is stored in
  the clear, which is acceptable but undocumented).
- `backend/tests/test_seed.py`: fund colors are checked against constants only; no test ties
  the fund mapping of each seeded category to the fund purposes in PRD F2 (for example that
  `Zakat, Infaq, Sedekah` is on `emas` and `Dana Darurat` on `hijau`).
- `backend/bububook/core/db.py` line 100 (`get_session`): "rolled back on error" has no test.
  The probe showed a rejected rename leaves the row unchanged, so the behavior is right.
- Fix: add the missing cases alongside the fixes above.

VERDICT: PASS
