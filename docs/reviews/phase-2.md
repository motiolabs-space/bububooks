# Review: Phase 2 (Import pipeline)

Branch `phase-2`, range `phase-1-done..HEAD` (5 commits, 33 files). Reviewed against
`docs/PRD.md` (F1, privacy) and `docs/BUBUBOOK_BUILD.md` (sections 6, 7.1, 8, and 10 Phase 2).
No source code was changed.

## What was run

- `bash scripts/verify.sh`: exit 0, `VERIFY OK`. Backend: ruff, ruff format, mypy pass; pytest
  266 passed, 1 warning. Frontend: eslint, prettier, typecheck, vitest (3), build pass.
- Two probe scripts kept outside the repo, run with `.venv/Scripts/python`:
  - `parse_amount`, `parse_date`, `safe_filename`, `mask_numbers` on about 70 inputs;
  - the real pipeline (`import_path`) on fresh migrated SQLite databases in a temp folder, with
    synthetic CSV files: remembered mappings, overlapping periods, repeated rows, debit/credit
    pairs, direction columns, unreadable rows, an oversized number, an unsupported file.
  Results are cited in the findings.
- Not run: PostgreSQL (none on this machine; those notes come from reading the code), the
  watcher by hand (its 8 tests passed in the suite), a real `bububook start`.

## Acceptance items

| Item | Result | How it was checked |
|---|---|---|
| Importing the same fixture twice yields zero new rows | PASS | `test_importing_the_same_file_twice_adds_zero_rows` and the API, CLI, and watcher versions pass. Probe: same rows in other bytes add 0; an overlapping file adds only the new rows; two identical rows on one day are both kept, and a later file with three of them adds exactly one. |
| Tests use synthetic fixtures only | PASS | All fixtures are built in `backend/tests/import_fixtures.py` and written to `tmp_path`. No test reads `data/` or `samples/`. |

Scope items (watcher, upload endpoint, generic CSV/XLSX importer with mapping, PDF text path,
dedup, file moves) all exist and have tests. Two of them have correctness bugs: see H1 and H2.

Other checks requested:

- Data leaving the machine: none in this phase. No HTTP client is imported in
  `backend/bububook`; the PDF extractor is an interface with no implementation. See M4 for
  what that interface would send once Phase 3 wires it.
- Logging raw statement contents: none found. Log lines carry the import id, status, counts,
  and exception type names. Two tests assert this.
- Invented statement formats, channel URLs, Coach Ferra content: none. `parsers/plugins/` is
  empty, the header word lists are generic, no URL was added.
- PostgreSQL: migration `0002` and the queries are portable (batch add column, `sa.false()`,
  generic JSON, `IN` in chunks of 500, `BigInteger` money). See L9 for one unbounded value.
- Money math: integer rupiah throughout, half-up rounding of decimals, debit/credit pairs
  and direction columns read correctly in the probe (`10.000,00` debit gives -10000,
  `5.000.000,00` credit gives 5000000). The sign bug in H1 is the exception.
- Path handling: upload names never reach the file system unsanitized (staging name is a
  uuid plus a cleaned suffix; `../../etc/passwd` becomes `passwd`, `..` becomes `berkas`,
  stored names get a hash prefix). No traversal found.

## CRITICAL

None.

## HIGH

### H1. `Rp 50.000,-` is read as a negative amount, and the file is imported without asking

File: `backend/bububook/parsers/values.py`, lines 222 to 225 (`parse_amount`, the
`text.endswith("-")` branch).

The Indonesian way of writing a whole amount, `Rp 5.000.000,-` (the `,-` stands for `,00`),
is taken as a trailing minus. Probe: `parse_amount("1.250.000,-")` returns `-1250000`,
`parse_amount("Rp 50.000,-")` returns `-50000`. In the pipeline, a file whose amount column
is `"Rp 5.000.000,-"` and `"Rp 250.000,-"` was imported straight away with confidence 1.0
and both incomes were stored as expenses (`pengeluaran`, -5000000 and -250000). The
"all amounts are positive, ask the user" guard (`generic_csv.py` line 441) is defeated
because the wrong negatives count as proof of sign.

Fix: before the sign checks, strip a trailing `,-` or `.-` (regex `[.,]-$`, also `,--`) and
treat it as "no decimals", not as a sign. Keep `50.000-` (no separator before the minus) as
negative. Add test cases: `1.250.000,-`, `Rp 50.000,-`, `-50.000,-` (negative), and a
pipeline test that a column of `,-` amounts waits for confirmation.

### H2. A remembered mapping drops transactions when the header row moves, and reports success

File: `backend/bububook/services/imports.py`, lines 357 to 369 (`_process_table`);
`backend/bububook/parsers/generic_csv.py`, lines 541 to 550 (`mapping_fits`).

The remembered mapping stores `header_row` as an absolute row number of the first file. A
later file with the same header but fewer lines above it is read from the old position, so
its first rows are treated as preamble. Probe: file 1 had three lines before the header and
was imported with an account (which remembers the mapping automatically, line 375). File 2
had one line before the same header and 12 transactions. Result: `processed`, confidence
1.0, `row_count` 10. The first two transactions were lost with no warning, and because the
file hash is now recorded, importing the file again is skipped. `mapping_fits` cannot catch
this: it only counts the rows after the old header position.

Fix: when a remembered mapping is reused, replace its `header_row` with the header row
detected in the current file (`find_header_row(grid)`, the same row the signature was built
from) before `mapping_fits` and `parse_grid`: `mapping.model_copy(update={"header_row":
detected})`. Add a test with a shorter and a longer preamble than the remembered file.

## MEDIUM

### M1. Rows that cannot be read are skipped without a trace

File: `backend/bububook/parsers/generic_csv.py`, lines 507 to 533 (`parse_grid`);
`backend/bububook/services/imports.py`, lines 367, 376, 590 (only `.transactions` is used).

`ParsedTable.skipped_rows` is computed and then thrown away. With a confident detection
(0.8) or a remembered mapping (`mapping_fits` accepts 80%), up to about one row in five can
have an unreadable date or amount and the import still ends as `processed` with no hint.
Many skipped rows are harmless (totals, wrapped descriptions), but the user cannot tell.

Fix: store the count on `import_files` (new column `skipped_count`, or inside the `mapping`
JSON), return it in `ImportRead`, and print it in `describe_outcome`. Consider setting
`needs_review` when it is above zero.

### M2. A database error during an import crashes the failure handler; the file is never filed

File: `backend/bububook/services/imports.py`, lines 473 to 484.

Line 480 reads `record.source_type` before `session.rollback()` on line 481. After a failed
flush this raises `PendingRollbackError`, so `_fail` never runs. Probe: a CSV with the
amount `99999999999999999999999` raised `OverflowError` inside the flush, then
`PendingRollbackError` out of `import_path`. Result: the `import_files` row stays `pending`
with no mapping, the inbox file stays in the inbox and is retried at every start, an upload
answers 500 and its file is deleted while the row stays `pending` for good. An
`IntegrityError` on `dedup_hash` (CLI and server importing at once, see L5) takes the same
path.

Fix: call `session.rollback()` first, then `session.get_one(...)`; keep the source type in a
local variable set where it is assigned (or read it after the reload and accept the
default). Add a test with a plugin whose rows make the flush fail and assert `failed/`
holds the file and the status is `failed`.

### M3. `-50.000 DB` becomes a positive amount

File: `backend/bububook/parsers/values.py`, lines 214 to 221.

A debit mark sets `negative = True`, then a leading minus flips it back
(`negative = not negative`). Probe: `parse_amount("-50.000 DB")` returns `50000`. A minus
plus a debit mark both mean money out.

Fix: use `negative = True` for the leading minus instead of toggling. Decide separately
what `-50.000 CR` means (suggested: negative, a reversal) and test both.

### M4. The PDF extractor interface would send the whole statement text to the AI provider

File: `backend/bububook/services/imports.py`, line 403; `backend/bububook/parsers/pdf_text.py`,
lines 24 to 42 and 73 to 81.

PRD line 176: "Only date, amount, and description are ever sent to an AI provider; account
numbers are masked." The interface passes every line of the PDF (holder name, address,
balances, and so on) with only long numbers masked. Nothing is sent today because no
extractor exists, but Phase 3 will implement this interface as written. The masking also
misses grouped numbers. Probe: `123-456-7890`, `1234 5678 90`, `0812 3456 7890`, and
`3712 345678 95006` pass through unchanged.

Fix: record the conflict between PRD line 176 and build spec 7.1 step 5 in
`docs/ASSUMPTIONS.md` and ask the owner before Phase 3. In code, at least: mask digit groups
joined by spaces or hyphens that total 10 or more digits, and send only lines that contain a
date or an amount (drop the header block of the statement).

### M5. Malformed and oversized numbers are accepted as amounts

File: `backend/bububook/parsers/values.py`, lines 145 to 173 (`_plain_number`).

Probe: `1.2.3` gives 123, `1.250.00` gives 125000, `1.250.000.00` gives 125000000 (should
be 1250000 or rejected), `50k` gives 50 (the `k` is read as a credit mark), and a 23-digit
string becomes a 23-digit integer (which then triggers M2). `\d` also matches non-Latin
digits.

Fix: when a mark is used as a thousands separator, require groups of exactly three digits
after the first (`^\d{1,3}(?:[.,]\d{3})+$`); treat a last group of two digits after repeated
dots as decimals or return `None`. Return `None` when the result is outside
`±10**13` (the bound `ExtractedTransaction` already uses). Drop the one-letter marks `d`,
`k`, `c` unless a space or digit boundary and a known column context support them. Use
`[0-9]` instead of `\d`.

### M6. The upload size limit is checked after the whole body is already on disk; inbox and CLI files have no limit

File: `backend/bububook/api/imports.py`, lines 54 and 63 to 69;
`backend/bububook/parsers/generic_csv.py`, lines 194 and 229.

Starlette parses and spools the full multipart body before the handler runs, so the 25 MB
check only limits the second copy. `read_csv_grid` then loads the file into memory with
`read_bytes()`, and `read_excel` expands a workbook fully (a small zipped XLSX can expand to
gigabytes). Files that arrive through the inbox or `bububook import` have no size check at
all. The default bind is 127.0.0.1, so this is a robustness issue, not a remote one, until
the app runs on a VPS (Phase 7).

Fix: reject by `Content-Length` before reading (a dependency that checks the header, plus
the existing streamed check), and check `path.stat().st_size` at the top of `import_path`
so every entry point fails with a clear Bahasa Indonesia message. For XLSX, open with
`openpyxl.load_workbook(read_only=True)` and stop after a row limit.

### M7. Missing tests for the cases above and for failure paths

Files: `backend/tests/test_parser_values.py`, `backend/tests/test_imports_service.py`,
`backend/tests/test_imports_api.py`.

Not covered: the `,-` suffix (H1); a remembered mapping on a file with a different
preamble length (H2); a database error inside the pipeline (M2); `-50.000 DB` (M3);
malformed groupings (M5); an upload whose name contains path parts (only `safe_filename` is
unit tested, not the endpoint); a move that fails (`_file_away` swallowing `OSError`) and
what the next start does; `0,00` and `-` fillers in a debit/credit pair (the probe shows
`0,00` works and `-` fillers send the file to `pending`, which is safe but untested).

Fix: add the tests listed in each finding.

## LOW

- L1. `backend/bububook/parsers/values.py` line 86: two-digit years always add 2000
  (`05-Jan-99` gives 2099). Fix: pivot (for example, above the current year plus 1 means 19xx)
  or reject dates in the future by more than a year.
- L2. `backend/bububook/parsers/generic_csv.py` line 482: when a date column proves both
  orders (mixed file), `day_first` stays true and the other rows are skipped silently.
  Fix: lower the confidence below `CONFIDENT` when both proofs are present.
- L3. `backend/bububook/parsers/generic_csv.py` lines 284 to 293: in a file without a
  header, a data row whose cells contain two role words (for example a description "debit"
  and a `CR` cell) is taken as the header and not imported. Fix: require that a header row
  has no cell that parses as a date or an amount.
- L4. `backend/bububook/services/watcher.py` lines 129 to 146: a file that is not readable
  within 30 seconds is dropped from the queue and stays in the inbox until a new event or a
  restart. Fix: put it back on the queue with a delay.
- L5. `backend/bububook/services/imports.py` line 86, `backend/bububook/cli.py` lines 74 to
  92, `backend/bububook/main.py` line 71: `_IMPORT_LOCK` is per process. `bububook import`
  while the server runs can race the watcher for an inbox file (an `OSError` from
  `sha256_of` is not a `DomainError`, so the CLI shows a traceback), and the server's
  `clean_staging` at start can delete the CLI's staged copy. Fix: catch `OSError` in the CLI
  loop, and give staging files of the CLI their own prefix or skip files younger than a
  minute in `clean_staging`.
- L6. `backend/bububook/services/imports.py` lines 245 to 253: when the move fails, the
  record says `processed` or `pending` but the file is still in the inbox; a `pending` one
  can then not be previewed ("Berkas impor tidak ditemukan lagi"). Fix: on a failed move
  for a pending file, fall back to a copy, or mark the import failed with a message.
- L7. `backend/bububook/services/imports.py` lines 261 to 277: the remembered account is
  stored by id. SQLite reuses ids after a delete, so a new account can inherit the mapping
  of a deleted one. Fix: clear `account_id` in the remembered settings inside
  `delete_account`.
- L8. `backend/bububook/services/imports.py` lines 189 to 195: `safe_filename("a.csv.")`
  keeps the trailing dot, which Windows strips from file names, and non-ASCII letters become
  `_` in the name shown in the history. Fix: strip trailing dots and spaces from the final
  name; keep Unicode letters in the display name and sanitize only the stored name.
- L9. `backend/bububook/parsers/values.py` line 203: an integer cell from XLSX is returned
  with no bound; on PostgreSQL a value above the 64-bit range fails at insert as it does on
  SQLite. Covered by the bound suggested in M5.
- L10. `backend/bububook/parsers/pdf_text.py` line 21 and line 56: pages after the 200th
  are ignored without a message. Fix: raise a `ParseError` or set `needs_review` with a note.
- L11. `backend/bububook/services/imports.py` line 523 and `backend/bububook/api/imports.py`
  line 43: `GET /api/imports` returns at most 200 rows with no paging. Fix: add `limit` and
  `offset` query parameters.
- L12. `backend/bububook/parsers/generic_csv.py` lines 523 to 530: with a direction column
  and `negate_amount` both set, the sign from the direction column is flipped again.
  Fix: skip `negate_amount` for rows whose sign came from the direction column.

VERDICT: FIX

## Fixes applied

Verified with `bash scripts/verify.sh` (exit 0). Each new test was checked to fail on the
code before the fix.

| Finding | Status | What was done, or why not |
|---|---|---|
| H1 | FIXED | `parse_amount` strips a trailing `,-` / `.-` (also `,--`) as "no decimals" before the sign checks; `50.000-` stays negative. Unit cases plus a pipeline test that a column of `,-` amounts waits for confirmation and is stored as income. |
| H2 | FIXED | A reused remembered mapping takes the header row found in the current file before `mapping_fits` and `parse_grid`. Test with 0, 1, 3, and 6 preamble lines against a mapping remembered from 3. |
| M1 | FIXED | The skipped-row count is stored in the `mapping` JSON (`skipped_rows`, no migration), returned as `skipped_count` in `ImportRead`, and printed by `describe_outcome`. `needs_review` is not set: total and note rows are normal. |
| M2 | FIXED | The failure handler rolls back before touching the record; the source type is kept in a local variable. Test with a plugin whose row overflows at flush: status `failed`, file in `failed/`, session usable, retry works. |
| M3 | FIXED | A leading minus sets negative instead of toggling. `-50.000 DB` and `-50.000 CR` are both negative (tested). |
| M4 | DEFERRED (documented) | The PRD/spec conflict is recorded in `docs/ASSUMPTIONS.md` as an open question for the owner, with the rule Phase 3 must follow until answered. No code change: nothing is sent today, masking grouped digits would also mask dates and amounts on the same line (an existing test guards `2026-02-02 jumlah 1250000`), and choosing which lines to send belongs to the extractor design in Phase 3. |
| M5 | FIXED | Thousands marks need groups of three digits (`1.2.3`, `1.250.00`, `1.250.000.00` rejected); amounts beyond 10^13 rejected for text, int, and float cells (covers L9); one-letter marks need a space before them (`50k` rejected, `25.000 K` kept); `[0-9]` instead of `\d`. |
| M6 | PARTLY FIXED | `import_path` checks the file size for every entry point and files an oversized file under `failed/` with a Bahasa Indonesia message (tested). DEFERRED: rejecting an upload by `Content-Length` before the framework spools it (needs middleware, the form is parsed before dependencies run) and a read-only, row-limited XLSX reader (changes how cells are read; not small). Both matter once the app is exposed on a VPS (Phase 7). |
| M7 | FIXED | Tests added for H1, H2, M1, M2, M3, M5, M6, `0,00` and `-` fillers in a debit/credit pair, and a failed move followed by the next run. An upload name with path parts was already covered by `test_upload_of_an_unsupported_file_is_recorded_as_failed`. |
| L1 to L8, L10 to L12 | DEFERRED | LOW findings are out of scope for this pass. |
| L9 | FIXED | Side effect of the bound added for M5. |
