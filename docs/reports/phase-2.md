# Phase 2 report: Import pipeline

Branch `phase-2`. Scope: build spec section 10, Phase 2 only ("Inbox watcher, upload endpoint,
generic CSV/XLSX importer with mapping, PDF text path, dedup, file moves"), following build
spec 7.1 and PRD F1.

## Plan that was followed

1. Dependencies and schema: pandas, openpyxl, pdfplumber, watchdog, python-multipart; five new
   columns on `import_files` with migration `0002`; a `data/pending/` folder.
2. Parsers: the plugin contract, cell readers for dates and rupiah, the generic CSV/XLSX
   importer with column detection, the PDF text path, the plugin registry.
3. Pipeline service: hash, skip, detect, insert new rows, move the file; pending mapping and
   confirmation; remembered mappings.
4. Entry points: inbox watcher, `/api/imports` endpoints, `bububook import`.
5. Tests next to each step, docs, `scripts/verify.sh`.

## What was built

- **Parser contract** (`backend/bububook/parsers/base.py`): `RawTransaction`, the
  `StatementParser` protocol from the spec, and `ParseError` (a Bahasa Indonesia message that
  never quotes the file).
- **Cell readers** (`parsers/values.py`): dates in ISO, `DD/MM/YYYY`, two-digit years, month
  names in Bahasa Indonesia and English, with or without a time; amounts in Indonesian
  (`1.250.000,50`) and English (`1,250,000.50`) style, with `Rp`/`IDR`, a leading or trailing
  minus, brackets, and `DB`/`CR` marks. The result is signed integer rupiah.
- **Generic CSV/XLSX importer** (`parsers/generic_csv.py`): reads CSV (delimiter and encoding
  detected, preamble rows tolerated) and XLSX (first sheet) into a grid; finds the header row;
  detects the date, description, and amount columns (one signed column, or a debit and credit
  pair, plus an optional DB/CR column), never taking a balance column for the amount; returns
  a confidence from 0 to 1. `ColumnMapping` is the mapping the user can confirm or change.
- **PDF text path** (`parsers/pdf_text.py`): text and tables through pdfplumber; number
  masking that keeps the last 4 digits; the `PdfTransactionExtractor` interface an AI provider
  will implement in Phase 3; strict Pydantic validation of the extractor's JSON.
- **Plugin registry** (`parsers/registry.py`): loads `PARSERS` from modules in
  `parsers/plugins/` and asks them first. No plugin ships, because `samples/` has no files.
- **Pipeline** (`services/imports.py`): sha256 of the file, skip when already imported,
  plugin, then generic CSV/XLSX, then PDF; insert only rows whose `dedup_hash` is new; move
  the file to `processed/` or `failed/`. A low-confidence CSV/XLSX waits in `pending/` with
  the proposed mapping; confirming imports it and remembers the mapping (and the account) for
  files with the same header. A failed file can be tried again. Imports run one at a time.
- **Inbox watcher** (`services/watcher.py`): watchdog observer plus one worker thread; picks
  up files already in the inbox at start, waits until a file has stopped growing, ignores
  temporary files. Starts and stops with the app; `BUBU_WATCH_INBOX=false` turns it off.
- **API** (`api/imports.py`, `schemas/imports.py`): `POST /api/imports` (multipart upload,
  optional `account_id`, 25 MB limit), `GET /api/imports`, `GET /api/imports/{id}`,
  `GET /api/imports/{id}/preview`, `POST /api/imports/{id}/mapping`.
- **CLI**: `bububook import [PATH] [--account ID]`. A file or folder is copied before it is
  imported, so the original stays; with no path it imports `data/inbox/`. Exit code 1 when a
  file fails.
- **Schema**: `import_files.account_id`, `stored_name`, `mapping`, `duplicate_count`,
  `needs_review` (migration `0002`, with a working downgrade and defaults for existing rows).
- **Small fix outside the phase**: deleting an account that has import history but no
  transactions now clears the link instead of hitting the new foreign key.
- **Phase 1 review**: M1 (an id outside the integer range returns 500) is avoided in the new
  router (`ge=1, le=2147483647` on path, form, and body ids, with a test). The accounts and
  categories routers were not touched, so M1 stays open there. M2 to M5 and the LOW findings
  were left alone.

## Acceptance checks

| Check | Result | Evidence |
|---|---|---|
| Importing the same fixture twice yields zero new rows | PASS | `test_imports_service.py::test_importing_the_same_file_twice_adds_zero_rows` (4 rows, then still 4, one `import_files` row). Also proven through the upload endpoint (`test_imports_api.py`, second upload answers 200 with `duplicate: true`), the CLI (`test_cli.py`), and the watcher (`test_watcher.py`). Same rows in different bytes (`row_count` 0, `duplicate_count` 4), overlapping periods (2 new, 2 skipped), and the same rows as CSV then XLSX are covered too. |
| Tests use synthetic fixtures only | PASS | Every fixture is built in `backend/tests/import_fixtures.py` (made-up rows such as "Kopi Contoh", a hand-built one-page PDF, workbooks written with openpyxl) and written to `tmp_path`. No test reads `data/` or `samples/`; no real bank or app layout is imitated. |

Phase 2 scope items, each with tests:

| Item | Result | Where |
|---|---|---|
| Inbox watcher | PASS | `test_watcher.py` (8 tests, each wait has a 15 second deadline and every watcher is stopped) |
| Upload endpoint | PASS | `test_imports_api.py` (11 tests) |
| Generic CSV/XLSX importer with mapping | PASS | `test_generic_csv.py` (23 tests), `test_parser_values.py` (77 cases), mapping flow in the service and API tests |
| PDF text path | PASS | `test_pdf_text.py`, PDF cases in `test_imports_service.py` (AI off fails clearly, extractor answers validated, numbers masked) |
| Dedup | PASS | see the first acceptance row |
| File moves | PASS | `test_files_move_to_processed_failed_and_pending` and the checks on folder contents throughout |

Checked by hand on a scratch data folder: `bububook import` of one file twice (2 new rows,
then "sudah pernah diimpor"), then `bububook start` on a spare port with a second file copied
into `inbox/` while it ran (imported by the watcher within 3 seconds: 1 new, 1 duplicate), then
the same file uploaded with curl (200, `duplicate: true`). The server log showed only the
import id and counts.

## Verify output (`bash scripts/verify.sh`)

Exit code 0, `VERIFY OK: all checks passed`.

- backend: ruff check PASS, ruff format --check PASS, mypy PASS (58 files), pytest PASS
  (266 passed, 1 warning, about 40 seconds). The warning is the existing Starlette notice about
  `httpx` in the test client.
- frontend: eslint PASS, prettier --check PASS, typecheck PASS, vitest PASS (3 tests), build
  PASS. The frontend was not changed in this phase.

`scripts/verify.sh` needed no new command; it now also clears `BUBU_WATCH_INBOX` from the
environment. It uses no network and no Docker.

## Skipped or uncertain

- **No source-specific parser** (BCA, Mandiri, Gojek, Shopee, Tokopedia, or any other):
  `samples/` is empty and `docs/DECISIONS.md` section 3 is blank. Those files go through the
  generic importer. Detection is tested only on synthetic tables, so real exports may land in
  "needs mapping" more often than hoped, or in rare cases be read with a wrong column; the
  first real samples should be tried before release.
- **PDF import always fails for now.** The extractor interface, the JSON validation, and the
  masking are in place and tested with a fake extractor, but no AI provider exists until
  Phase 3. With `BUBU_AI_PROVIDER=none` the message tells the user to switch AI on or use
  CSV/XLSX; with a provider set it says PDF reading is not available yet. Phase 3 has to set
  `app.state.pdf_extractor` (and pass an extractor to the watcher and the CLI).
- **No frontend.** The Impor screen (drag and drop, history, mapping confirmation) is Phase 6;
  the endpoints it needs exist.
- **Imported rows are uncategorized and unallocated.** They are stored as `pemasukan` or
  `pengeluaran` with scope `pribadi`, no category, and no `income_allocations`. Phases 3 and 4
  must process rows that already exist, not only new ones.
- **Account and dedup.** `dedup_hash` includes the account, as the spec says, so the same
  statement imported once with an account and once without is not recognized as a duplicate.
  To make that rare, the account chosen for a source is remembered with its mapping. The other
  side of that choice: two accounts whose exports share the same header get the remembered
  account when a file is dropped in the inbox without one. Listed in `docs/ASSUMPTIONS.md`.
- **Ambiguous dates.** `03/04/2026` is read day first unless the column proves otherwise. A
  month-first export whose days are all 12 or lower would be read wrongly without a warning.
- **Not run:** PostgreSQL (none on this machine); only portable SQLAlchemy is used. The
  watcher was run on Windows only. The CI workflow was not executed, because nothing is pushed.
- **Review findings left open:** phase 0 and phase 1 MEDIUM and LOW findings other than the
  part of M1 described above.
- New assumptions are appended to `docs/ASSUMPTIONS.md` (lines starting with "Phase 2:").
