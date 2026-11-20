# BubuBook Run Summary

**Status: all 8 phases (0 to 7) completed, followed by three rounds of fixes.**
Latest branch: `low-fixes` (stacked on `review-fixes`, `e2e-fixes`, and
`phase-7`, in that order). Nothing was pushed or merged. Each phase has its own branch
`phase-N` and a tag `phase-N-done`.

Last verify on `low-fixes`: `bash scripts/verify.sh` exits 0 (1107 backend
tests, 166 frontend tests, ruff, mypy, eslint, prettier, typecheck, frontend build).

After the phases:

- `e2e-fixes`: an end-to-end test of the running app (`docs/E2E_REPORT.md`,
  scripts in `scripts/e2e/`) found 9 problems, B1 to B9. All are fixed and were
  re-tested on a running instance.
- `review-fixes`: the open MEDIUM review findings were closed
  (`docs/reviews/open-findings-fixes.md`), and a "Kategori & Aturan" screen was added.
- `low-fixes`: the 93 LOW review findings were triaged and the 72 that were still
  open and fixable were fixed (`docs/reviews/low-findings.md`, one row per finding).

**Not verified: the Docker image has never been built or run.** The Docker
daemon was not running on this machine, so the Phase 7 acceptance check
(`docker compose up` gives a working app on port 8787 with persisted data) is
NOT RUN. To check it: start Docker Desktop, then run `bash scripts/docker-check.sh`.

## Phases

| Phase | What | Review verdict | After the verdict | Tag |
|---|---|---|---|---|
| 0 | Scaffold | PASS | no fix step | `phase-0-done` |
| 1 | Data model | PASS | no fix step | `phase-1-done` |
| 2 | Import pipeline | FIX (2 HIGH) | both fixed, verify passed | `phase-2-done` |
| 3 | Categorization and AI providers | FIX (2 HIGH) | both fixed, verify passed | `phase-3-done` |
| 4 | Allocation, plans, reminders | FIX (2 HIGH) | both fixed, verify passed | `phase-4-done` |
| 5 | Mood engine and mascot packs | FIX (1 HIGH) | fixed, verify passed | `phase-5-done` |
| 6 | Frontend (12 PRD screens) | FIX (3 HIGH) | all fixed, verify passed | `phase-6-done` |
| 7 | Packaging and docs | PASS | no fix step | `phase-7-done` |

No review found a CRITICAL issue. Verify never failed at a gate, so the repair
prompt was never needed. A FIX verdict was not re-reviewed after the fix step
(the process has no second review); the fixes are listed under "Fixes applied"
in each `docs/reviews/phase-N.md`.

Run incidents:

- The first run stopped before kickoff because `PRD.md` and `BUBUBOOK_BUILD.md`
  were missing from `docs/`. It resumed once they were added.
- The build subagents for Phase 1 and Phase 6 stalled partway. A fresh subagent
  picked up the uncommitted work and finished each phase.
- One verify run in Phase 5 took 23 minutes (each API test migrated a fresh
  database). The Phase 5 fix step added a per-session template database; the
  suite now takes about 2 to 3 minutes.

## Open findings

No CRITICAL or HIGH finding is open. The MEDIUM findings from the phase reviews
were closed on branch `review-fixes`; see `docs/reviews/open-findings-fixes.md`
for what changed and which test proves each one. Still open:

| Phase | Finding | Why it is open |
|---|---|---|
| 1 | M5: nothing has ever been run against a real PostgreSQL server | No PostgreSQL on this machine |
| 2 | M4: PDF text to AI conflicts with the PRD privacy rule | Resolved by design (only masked lines with a date and an amount are sent); the owner should confirm |
| 7 | M3: the Docker restore command in the README was never run | Docker daemon not running |

Closed on `review-fixes`, each re-checked on a running instance by the
orchestrator where marked:

- Phase 0 M3: a missing asset now answers 404 (checked live).
- Phase 1 M1: an id outside the integer range answers 422, not 500 (checked live).
- Phase 1 M2: names are compared the same way on every database (tests only).
- Phase 2 M6: CSV and XLSX are capped at 200.000 rows and 200 columns (tests only).
- Phase 3 M3: AI-read PDF rows must match the day and month on their line (mocked tests only).
- Phase 5 M2: index migration `0005`; the mood query went from about 21 ms to 3 ms at 50.000 rows (builder's timing).
- Phase 6 M3: new "Kategori & Aturan" screen at `/kategori` (opened live; rule list and forms render).
- Phase 7 M1: README VPS options corrected; `docker-compose.vpn.yml` added (validated with `docker compose config` only).
- Phase 7 M2: Host and Origin checks; a foreign Host gets 400 and a cross-origin write gets 403 (checked live). New setting `BUBU_ALLOWED_HOSTS`.
- Phase 7 M4: Node.js requirement corrected to `^22.22.2 || ^24.15.0 || >=26` (only Node 26 was run).
- Phase 7 M5: more backup and packaging tests.

Behavior changes from these fixes that the owner should know:

- Opening the app under a LAN name or behind a proxy answers 400 until that
  name is listed in `BUBU_ALLOWED_HOSTS`.
- Transactions dated more than a year ahead are refused; such import rows are skipped.
- Files with more than 200 columns are refused.
- A strategy can be scheduled for a coming month and cancelled before it starts.
- The database gets migration `0005` on the next start.

LOW findings: 93 in the phase reviews, triaged in `docs/reviews/low-findings.md`.
72 were fixed on `low-fixes`, 10 had already been fixed by earlier rounds, and
11 are left:

- Owner decision or missing service: P4-L1 (a plan deposit whose type is changed
  loses its plan), P4-L2 (`saved_amount` never goes below zero), P4-L6 and P5-L6
  (PostgreSQL only), P7-L9 ("sumber terbuka" wording while no license is chosen).
- Not fixed on purpose: P1-L2, P1-L6, and the design items P6-D5, D12, D14, D19
  (reasons in the triage file).

Three fixes are narrower than the finding asked for: migrations are all or
nothing on the migration connection only (P1-L3), a match-all regex is refused
for new rules only (P3-L3), and only the parsed mascot manifest is cached (P5-L2).

Behavior changes from the LOW fixes:

- The access log no longer shows query strings, so typed search text stays out of it.
- Migration `0006` adds range checks on fund percentages and the mood meters.
- `Lainnya` and `Pemasukan Lainnya` cannot be deleted.
- Accounts can be renamed and deleted in Pengaturan.
- An amount typed as `1,5` is refused instead of saved as Rp2 (`1,5jt` still works).
- A CSV whose dates mix day-first and month-first waits for confirmation; a PDF
  above 200 pages is refused; a two-digit year such as `99` reads as 1999.
- The allocation CSV has a second section with the balance of each Pos Dana.
- The README and the Pengaturan hint give safe restore steps (remove left-over
  `-journal`, `-wal`, `-shm` files). The plain-run steps were tried on a scratch
  folder; the Docker variant was not run.

Checked by the orchestrator after the round: full verify, the API scenarios in
`scripts/e2e/` on a clean instance (88 of 89; the one failure is the known-wrong
test D5), and the owner's database migrating to `0006` on start. No phone-width
check of the frontend changes was done.

Known gaps that are not review findings:

- No source-specific statement parser exists (no samples were supplied).
- No real AI call was ever made; providers are tested with mocked responses.
- The CI workflow has never run (nothing was pushed).
- Tips Keuangan shows no cards until the owner fills `content/links.json`.

## Design mismatches left

Every design mismatch rated MEDIUM or HIGH in the Phase 6 review was fixed.
Still open:

- 4 LOW design mismatches (D5, D12, D14, D19 in `docs/reviews/phase-6.md`); the other 15 were fixed on `low-fixes`.
- Pengaturan is one page of cards; the design has three pages (profile, AI, storage).
- Onboarding has four steps; the design has three.
- Detail Rencana uses a Recharts line chart instead of the design's hand-drawn SVG chart.
- Strategi Alokasi, Pencatatan Alokasi, Pendapatan, and Tips Keuangan have no
  design; they follow the same visual language.
- `sedih` uses the `bubu-lapar` artwork because the design has no sedih image.
- 13 design screens that are not in the PRD were not built (landing, login,
  register, wallets, chat, AI review, trends, insights, add-ons, security,
  house, rewards, emergency).
- Only the three HIGH fixes and a few MEDIUM ones were checked in a browser;
  several screens and the dark theme were compared by reading the CSS only.

## Decisions the owner should confirm

1. License (none chosen, so no LICENSE file).
2. Coach Ferra Trisiana's channel URLs for `content/links.json`, and whether she
   has confirmed the 60 / 20 / 10 / 10 split and the credit line.
3. The PDF-to-AI privacy rule (only masked date-and-amount lines are sent).
4. Real statement samples in `samples/` if source-specific parsers are wanted.

## Assumptions (full list from `docs/ASSUMPTIONS.md`)

- The project folder was not a git repository, so the orchestrator ran `git init`; the default branch is `master`.
- Spec files are read from `docs/` instead of the repo root and are not moved.
- Design reference: the zip was extracted to `docs/design-reference/`; `app.js` inside it was read, never executed.
- License: none chosen, so no LICENSE file is added.
- Tips Keuangan: channel URLs are blank, so `content/links.json` ships with empty URLs and those cards stay hidden.
- Statement samples: none supplied, so only the generic CSV, XLSX, and PDF text importers are built.
- 3 Warna Uang: the 60 / 20 / 10 / 10 split is used as written in the PRD; Coach Ferra's confirmation is still blank.
- Mood thresholds: sedih at 3 days and marah at 7 days without a record, editable in settings.
- Mascot artwork: the Bubu WebP files from the design reference are used for the `bubu` pack instead of placeholder SVGs.
- Mood artwork: there is no "sedih" image, so `sedih` renders `bubu-lapar.webp`; `peduli`, `waspada`, `santai` are optional extras.
- Coach Ferra credit: one neutral line, "Metode 3 Warna Uang oleh Coach Ferra Trisiana"; no photo, bio, or quotes.
- Templates Kejar Tabungan and Lunasi Utang reuse the generic fund names of Sederhana, because the PRD gives only their percentages.
- Rounding remainder of an income split goes to the fund with the lowest `sort_order` (Emas in the default strategy).
- Amounts are stored as signed integer rupiah; the API takes a positive amount plus a type and applies the sign.
- Mood on day 2 without a record is still senang (build spec thresholds), although the PRD table says "today or yesterday".
- Endpoints missing from the build spec but needed by the PRD are added: create and delete transaction, plan contribution, read settings, CSV export, backup.
- Python: the machine has 3.14 and no uv; the project uses a local `.venv` with uv installed inside it, and `requires-python >=3.12`.
- Fonts: Plus Jakarta Sans is bundled with the frontend or falls back to system fonts; nothing is fetched from Google at runtime.
- Design screens that are not in the PRD (login, register, wallets, AI chat, insights, add-on gallery, security audit, and others) are not built.
- Pos Dana colors come from the design palette: Merah `#da7b70`, Biru `#79afc4`, Hijau `#4b9f70`, Emas `#e7b54e`.
- Phase 0: `pyproject.toml` and `uv.lock` live at the repo root (the Python package is `backend/bububook`), so `uv run pytest` works from the root.
- Phase 0: `uv` is listed in the dev dependency group so that `uv sync` keeps the copy installed inside `.venv` (no global uv on this machine).
- Phase 0: only the dependencies needed so far are installed (FastAPI, Uvicorn, Pydantic, pydantic-settings, Typer); SQLAlchemy, Alembic, pandas, pdfplumber, watchdog and the AI SDKs are added in the phase that first uses them.
- Phase 0: the server binds to `127.0.0.1` by default (local first); `BUBU_HOST` or `bububook start --host` changes it for VPS or Docker use.
- Phase 0: `BUBU_FRONTEND_DIST` (default `frontend/dist`) was added so the location of the built frontend can be overridden in tests and packaging.
- Phase 0: `bububook import` is not registered yet; it arrives with the import pipeline in Phase 2. `bububook start` and `bububook doctor` exist.
- Phase 0: `content/links.json` ships with the platform name as the card description, because no description text was supplied and none may be written under Coach Ferra Trisiana's name.
- Phase 0: frontend uses Tailwind CSS v4 (CSS-first `@theme` tokens, no `tailwind.config.js`) and bundles Plus Jakarta Sans through `@fontsource-variable/plus-jakarta-sans`.
- Phase 0: the CI workflow runs `scripts/verify.sh` on Python 3.12 and Node 22; it has not been executed, because nothing is pushed.
- Phase 0: `mascots/bubu/` is not created yet; the mascot pack is built in Phase 5.
- Phase 1: the app runs the Alembic migrations and the seed on every start (both idempotent); `alembic upgrade head` from the repo root does the same migration by hand.
- Phase 1: the seeded 3 Warna Uang strategy has `effective_from` 2000-01-01 so that it also covers old imported transactions.
- Phase 1: seeding happens once per database; a flag row in `settings` (`seed.strategy`, `seed.categories`) stops deleted or renamed seed rows from coming back.
- Phase 1: default categories (names, icons, and their Pos Dana) are the builder's own generic list mapped by the fund purposes in PRD F2; none of it is attributed to Coach Ferra Trisiana.
- Phase 1: columns added beyond build spec section 6: `allocation_strategies.is_modified` (spec 7.3), `rules.is_regex` (spec says "substring or regex"); `transactions.account_id` is nullable for manual records without an account.
- Phase 1: enum columns are plain strings (no native database enum) and timestamps are stored in UTC, so SQLite and PostgreSQL behave the same.
- Phase 1: accounts and categories also get `GET /{id}`, `PATCH /{id}`, and `DELETE /{id}` (the phase says CRUD; build spec 8 lists only GET and POST). Deleting a row that is still in use returns 409.
- Phase 1: an account number sent to the API is masked before it is stored (all digits but the last 4 become `*`); account currency is fixed to IDR.
- Phase 1: an expense category must map to a fund key of the active strategy; a subcategory inherits the fund, icon, and color of its parent when not given. Sibling names are unique, ignoring case.
- Phase 1: review findings M1 and M2 of phase 0 were fixed here because the code was being changed anyway: `/api/docs` is off (schema stays at `/api/openapi.json`), and a relative `BUBU_DATA_DIR` or `.env` is resolved against the repo root.
- Phase 2: pandas 3.1, openpyxl 3.1, pdfplumber 0.11, watchdog 7.1, and python-multipart all have wheels for Python 3.14; no older version had to be pinned.
- Phase 2: a `data/pending/` folder was added next to `inbox/`, `processed/`, `failed/`. Uploads and CLI copies are written there first, and a CSV/XLSX file that waits for a column mapping stays there until the user confirms.
- Phase 2: `import_files` got five columns (migration 0002): `account_id`, `stored_name`, `mapping` (JSON), `duplicate_count`, `needs_review`. The spec's "needs review" for AI-read PDFs is the `needs_review` flag on a processed file, not a fourth status.
- Phase 2: `row_count` is the number of transactions a file added; rows skipped as duplicates are in `duplicate_count`.
- Phase 2: identical rows inside one file (same date, amount, description) are all kept. The first hashes exactly as build spec 6 says; the second and later ones add their position among the identical rows to the hash, so an overlapping file still matches row for row.
- Phase 2: `dedup_hash` uses `0` for "no account". The same rows imported once with an account and once without are therefore not recognized as duplicates.
- Phase 2: "remember it per source" is keyed by a hash of the header names, stored in `settings` as `import.mapping.<hash>`. The account chosen for that source is remembered with it and reused when a later file names no account. Files without a header row are never remembered.
- Phase 2: a remembered mapping is reused only when it still reads at least 80% of the file's rows; otherwise the file is detected again or waits for the user.
- Phase 2: a file whose amounts are all positive, with no debit/credit columns and no DB/CR marks, always waits for confirmation, because nothing tells income from expense. The confidence threshold for importing without asking is 0.8.
- Phase 2: dates are read day first (Indonesian style) unless a column proves month first (a second number above 12 and never a first number above 12). `1.250` and `1,250` are read as one thousand two hundred fifty rupiah. Amounts with decimals are rounded half up to whole rupiah.
- Phase 2: CSV files are read with the standard `csv` module (statement exports often have ragged preamble rows that pandas rejects); pandas with openpyxl reads XLSX. Only the first sheet of a workbook is read. Old `.xls` files are not supported.
- Phase 2: imported rows become `pemasukan` (positive) or `pengeluaran` (negative) with scope `pribadi` and no category; `setoran` and `transfer` cannot be told from a statement. Categorization (Phase 3) and income allocation (Phase 4) must also cover rows that were imported earlier.
- Phase 2: the same file dropped or uploaded again is skipped and moved next to the first copy (same bytes), so the inbox empties. A file that failed before is tried again instead of skipped, for example after AI is switched on.
- Phase 2: PDF without a plugin needs an AI extractor. The interface (`PdfTransactionExtractor`), the strict JSON check, and the masking of numbers with 10 or more digits (and 4x4 card numbers) exist now; no provider is wired until Phase 3, so every PDF currently fails with a message that says what to do instead.
- Phase 2: the inbox watcher starts with the app (`BUBU_WATCH_INBOX=false` turns it off) and waits until a file has stopped growing before reading it. Hidden files, `~$` lock files, `.tmp`, `.part`, `.crdownload`, `.download`, and README files in the inbox are ignored.
- Phase 2: `bububook import PATH` copies the file and imports the copy, so the user's own file is never moved; without a path it imports what is in `data/inbox/`. Uploads are limited to 25 MB.
- Phase 2: endpoints added beyond build spec 8: `GET /api/imports/{id}` and `GET /api/imports/{id}/preview` (column names, five sample rows, and the guess, for the mapping screen). `POST /api/imports` answers 200 instead of 201 when the file was imported before.
- Phase 2: deleting an account that has import history but no transactions clears the link on that history instead of failing.
- Phase 2 review fixes: an amount ending in `,-` or `.-` (`Rp 50.000,-`) is a whole amount, not a negative one; `50.000-` stays negative. A leading minus always means money out, also next to a `CR` mark (`-50.000 CR` is read as a reversal).
- Phase 2 review fixes: a mark that separates thousands must be followed by groups of exactly three digits, so `1.2.3`, `1.250.00`, and `1250,000` are not amounts and their rows are skipped. One-letter direction marks (`D`, `K`, `C`) need a space before them (`50k` is not an amount). Amounts beyond 10^13 rupiah are not accepted.
- Phase 2 review fixes: a remembered mapping keeps the columns only; the header row is found again in every file. The number of data rows that could not be read is kept in the `mapping` JSON of `import_files` (`skipped_rows`, no new column) and returned as `skipped_count`; such an import is still `processed` and not flagged for review, because total and note rows are normal in a statement.
- Phase 2 review fixes: the 25 MB limit now applies to every file that enters the pipeline (inbox and CLI too); a larger file is filed under `failed/` with a message. An upload is still spooled by the web framework before the limit is checked.
- OPEN QUESTION for the owner before Phase 3 (review M4): PRD privacy says only date, amount, and description are ever sent to an AI provider, but build spec 7.1 step 5 sends the text of an unrecognized PDF to the AI to find the transactions, and that text also holds the holder name, address, and balances. Nothing is sent today (no extractor is wired). Assumed until answered: Phase 3 must not wire a PDF extractor that sends full statement text to a remote provider; it should send only lines that hold a date and an amount, with numbers masked, or keep PDF reading to plugins and local models. The current masking also misses numbers written in groups (`123-456-7890`); a wider pattern would also mask dates and amounts on the same line, so it is left for the Phase 3 design.
- Phase 3: the open question above (review M4, PDF text to AI) is resolved the safe way, PRD first. An AI provider never gets statement text. `candidate_lines` keeps only lines that hold a date and an amount, masks account and card numbers in them, drops every line with a word about the account (saldo, total, limit, periode, alamat, NPWP, nomor rekening, jatuh tempo, and address words such as jl/rt/rw), and removes the last number of each line when it is provably a running balance (it equals the previous line's last number plus or minus another number on the line). Lines go out 50 per call with a year hint (a number, found locally). This applies to every provider, Ollama included.
- Phase 3: limits of that filter, accepted as best effort: a person's name that is part of a transaction line (a transfer description) is sent, as the PRD allows for descriptions; a balance printed on a transaction line is only removed when the arithmetic proves it (at least two lines); a transaction line that happens to contain one of the dropped words (for example a shop called "Total ...") is not sent and so not imported, which is why AI-read PDFs stay flagged `needs_review`.
- Phase 3: masking has two strengths. In a description (categorization) every run of 8 or more digits, also in groups with space, dot, dash, or slash, keeps only its last 4 digits. In a statement line (PDF) dates and amounts must stay readable, so only these are masked: 4x4 card numbers, 8 or more digits in a row, and numbers in dot or dash groups with 10 or more digits that are not a thousands-grouped amount. An amount of Rp10.000.000 or more written without thousands separators is masked too, so that line is read without it or not sent.
- Phase 3: besides date, amount, and masked description, a categorization call also carries the list of category ids, names, and kinds, because the model has to choose from them. Transactions are numbered 1 to 50 inside each call; database ids, accounts, scope, and file names are never sent.
- Phase 3: the Anthropic provider uses the official `anthropic` SDK 2.x (built on `httpx2`, both have wheels for Python 3.14) with a plain Messages call: system prompt, one user message, `max_tokens` 16000, no thinking, sampling, or structured-output parameters, because the model is whatever `BUBU_AI_MODEL` names and those parameters differ per model. The JSON shape is asked for in the prompt and checked with strict Pydantic models. No model name is hard-coded. `ANTHROPIC_API_KEY` is required; other SDK credential sources (profiles, tokens) are not used. Refusal fallbacks are not configured.
- Phase 3: the Ollama provider calls `POST {OLLAMA_BASE_URL}/api/chat` with `stream: false` and `format: "json"` through `httpx2` (no extra SDK). `httpx2` replaced `httpx` as the test client dependency, because the installed Starlette test client uses it.
- Phase 3: a provider that cannot work (`BUBU_AI_PROVIDER` set but `BUBU_AI_MODEL` empty, no Anthropic key, a bad Ollama address) stops `bububook start`, `import`, `categorize`, and the app itself with one clear message, and `bububook doctor` reports it. `bububook categorize --no-ai` still works.
- Phase 3: where a category came from is kept in `categorized_by` and `confidence`: a user rule is `rule` with 1.0, a built-in keyword is `rule` with 0.9, AI is `ai` with the confidence it reported, the user's own choice is `user` with 1.0. A row nothing matched goes to the fallback category with `categorized_by` empty and confidence 0, so later runs (new rules, AI switched on) pick it up again. No new column or migration was needed.
- Phase 3: the fallback category is `Lainnya` for money out and `Pemasukan Lainnya` for money in (an expense category on an income would draw from a fund in Phase 4). They are found by name; if the user renamed or deleted one, unmatched rows of that direction stay without a category.
- Phase 3: a category must fit the direction of the money: expense categories for `pengeluaran`, income categories for `pemasukan`, transfer categories for both. Rules, keywords, AI answers, and manual edits all follow this. Giving a row a transfer category does not change its type; Phase 4 has to decide how such rows (cash withdrawal, e-wallet top up) are treated in allocation.
- Phase 3: only `pemasukan` and `pengeluaran` rows are categorized automatically; `setoran` and `transfer` rows are the user's own. A category the user picked (`categorized_by = user`) is never changed by rules or AI.
- Phase 3: built-in keywords are generic Indonesian spending words and everyday merchant names matched as whole words; the longest keyword in a description wins. They point at seeded categories by name and switch off when the user renames or deletes that category. Words that are also names or parts of other words (tri, dana, air, les, rs, pasar, transfer) and bare e-wallet names (they also appear on purchases) are left out.
- Phase 3: existing rows are covered three ways: rows are categorized when a file is imported; a one-time backfill at app start (flag `categorize.backfill` in `settings`) runs rules and keywords, never AI, over rows from before this phase; `POST /api/categorize` (`mode` pending or all, `use_ai`) and `bububook categorize [--all] [--no-ai]` run it on demand.
- Phase 3: AI categorization runs inside the import (and inside `POST /api/categorize`), one call per 50 rows, so a large file with AI switched on keeps the upload request open until it is done. The first failed call stops the AI step for that run; the remaining rows go to the fallback and the run still succeeds, with the reason in `ai_error`. A failure in categorization never fails an import.
- Phase 3: user rules match a description ignoring case and spacing (plain text) or as a case-insensitive regular expression; they are tried by priority (highest first), then oldest first. A rule's `scope`, when set, is given to the rows it matches. A scope suggested by AI only replaces the default `pribadi`. A stored regex that no longer compiles is skipped. Creating a rule also applies the user rules to existing rows unless `apply_to_existing` is false; deleting a rule leaves categorized rows as they are.
- Phase 3: "a manual correction offers to create a rule" is `rule_suggestion` in the answer of `PATCH /api/transactions/{id}`: the longest run of words without digits in the description, with the chosen category. The client posts it to `POST /api/rules` when the user accepts. Nothing is created without that second call.
- Phase 3: endpoints added: `GET /api/transactions` (filters `month`, `account`, `category`, `scope`, `search`, plus `limit` and `offset`; the answer is `{items, total, limit, offset}`), `GET /api/transactions/{id}`, `PATCH /api/transactions/{id}` (category, scope, emergency flag), `GET/POST /api/rules`, `DELETE /api/rules/{id}`, and `POST /api/categorize` (not in build spec 8). `POST /transactions` and `DELETE /transactions/{id}` are left for Phase 4, where income allocation exists.
- Phase 3: tests run with a guard that refuses any network connection outside this machine, so a test that forgets to mock a provider fails instead of calling out.
- Phase 3 review fixes (H1, M4): the two masking strengths above are replaced by one mask: a run of 6 or more digits, in a row or in groups with up to three separator characters (space, dot, comma, underscore, colon, slash, dash) between digits, keeps only its last 4 digits. The floor is 6 because some account numbers have 7 digits; a shorter run (a 5-digit code) stays. A description is masked as a whole. In a statement line (PDF) only these stay readable: every date; a thousands-grouped number with a decimal part behind the other mark (`1.250.000,00`), anywhere; and up to four numbers that close the line (amount, or debit, credit, balance).
- Phase 3 review fixes (H1): limits of "numbers that close the line", chosen so that privacy wins over recall. A plain number (no thousands marks) counts only when it has 4 to 7 digits, does not follow another number, and nothing but a mark (`DB`, `CR`, `Rp`, a table border) stands behind it. A grouped number of 8 digits or more needs the same; words may follow only a grouped number of up to 7 digits (`25.000 TOKO`). A grouped number of 10 digits or more without a decimal part (Rp1.000.000.000 and up) counts only as the very last number of the line. Consequences: a line whose amounts are plain numbers next to each other (`50000 1250000`), or whose amount is followed by a reference number, is not sent and so not imported from an AI-read PDF; a 9-digit number in thousands groups right before the amount (`123.456.789 75.000`) is read as an amount, because it cannot be told from "amount, balance". AI-read PDFs stay flagged `needs_review`.
- Phase 3 review fixes (H2): Python's `re` has no timeout and a running match cannot be stopped (it holds the interpreter), and no new dependency was added, so a regex rule is checked before it runs instead of being timed: at most 100 characters; no repeat with a choice (`+`, `*`, `?`, `{n,m}`) and no alternation inside a repeated group; and a bound on how the repeats multiply, which leaves room for two open repeats (`.*`, `\w+`) plus a few short ones. A regex rule reads only the first 200 characters of a description; plain-text rules read all of it. The check uses the standard library's own regex parser (`re._parser`, a private module, present in Python 3.12 to 3.14). A stored rule that fails the check (from before the check, or edited by hand) is skipped, as a rule that does not compile already was. Harmless patterns of the refused shapes, such as `(foo|bar)+`, are refused too; the message says how to rewrite them.
- Phase 3 review fixes (M1): in mode `all`, a row that AI categorized earlier keeps its category when the run finds no rule, no keyword, and no new AI answer for it (AI off, AI failed, or the model left it out). Rows with `categorized_by` empty or `rule` still go to the fallback. Such rows are counted in `kept_ai` of the summary, which is not part of the API answer.
- Phase 3 review fixes (M2): `transactions.scope_set_by_user` (migration 0003, false for existing rows) is set when the user edits the scope; from then on rules and AI change the category of that row but not its scope. There is no way to unlock it yet; the user can set another scope. Scope edits made before this fix are not marked, because nothing recorded them.
- Phase 3 review fixes (M3): an AI answer for a PDF batch is rejected when it has more transactions than lines were sent (the import fails with a message), and a row is dropped when its amount, to the rupiah (give or take one for rounded decimals), stands on none of the lines of that batch. The date of a row is not checked against the lines: statement dates come in too many shapes (and often without a year) to compare safely, and a wrong date on a real amount is caught by `needs_review`.
- Phase 4: the fund an expense or deposit draws from is stamped on the row (`transactions.fund_id`, a fund of the strategy version that covers its date). This is what keeps earlier months unchanged when the strategy or a category changes later. Income and transfer rows carry no fund.
- Phase 4: the type decides how a row counts, not the kind of its category. Every `pemasukan` is split into Pos Dana and every `pengeluaran` draws from a fund, also when its category is a transfer category (cash withdrawal, e-wallet top up); an expense without an expense category draws from the fallback fund. To keep a row out of the funds the user changes its type to `transfer`.
- Phase 4: the fallback fund (expense without a category, or a fund key nothing else explains) is the fund with the largest percentage, which is the daily-living fund in every template.
- Phase 4 (phase 1 review M4): on a strategy change every fund key that disappears is mapped to a fund of the new version, in this order: the `category_fund_map` sent with the request, the fund with the closest purpose (merah and harian, biru and simpanan, hijau and lain, emas to lain, lain to hijau), then the fallback fund. Categories and life plans are rewritten to the new key, the map is stored in `settings` as `strategy.keymap.<id>`, and the balance of a removed fund carries over to the fund it was mapped to. Going from a generic template back to 3 Warna Uang puts what Dana Lain held under Uang Hijau (the two purposes cannot be told apart any more).
- Phase 4 (phase 1 review M3): when the Pos Dana of a parent category changes, the subcategories that had the same Pos Dana follow; a subcategory with its own Pos Dana stays. Expenses dated in the current strategy version move with the category; expenses of earlier versions keep their fund.
- Phase 4: a strategy version starts on the first day of a month: the current month by default, never a month still to come, and never earlier than the start of the previous version (so no saved history is rewritten). Scheduling a change for a later month is not supported. A second save in the same month replaces the first for that month; both rows are kept. A fresh install can replace the seeded strategy for all dates by sending `effective_from: 2000-01-01`.
- Phase 4: a new version is applied to everything already dated in its months: automatic splits are recalculated, a hand-made split is moved to the funds that replace the old ones (same total), expenses follow their category, deposits follow their fund or plan.
- Phase 4: a strategy counts as "Dimodifikasi" when the keys, names, percentages, or order of its funds differ from its template; color, icon, and the carry-over switch do not count. Reset goes back to the template of the current strategy, or to 3 Warna Uang for a custom one. A fund may have 0%.
- Phase 4: an income edit keeps a hand-made split only while it still totals the income and every fund still exists on the (new) date; otherwise the automatic split takes over without asking. `DELETE /api/transactions/{id}/allocation` also returns to the automatic split.
- Phase 4: a record made by hand gets a random `dedup_hash`, so two equal records are both kept; a statement imported later that contains the same purchase is not recognized as a duplicate of the hand-made record. Editing the date or amount of an imported row keeps its original hash, so importing the file again does not bring the old values back.
- Phase 4: fund month view: `used` is what `pengeluaran` and `setoran` took out; `remaining` = carry in + allocated - used; `percent_used` is used over (carry in + allocated) in basis points, null when something was spent with nothing available; `actual_percent` is the share of the month's spending. A fund that resets monthly gets no carry in; when it is switched back to carry over, only its last reset month comes along.
- Phase 4: months remaining for a plan are counted from today to the target date and rounded up (a month and a day is two months). The required monthly saving is rounded up to whole rupiah. When the target date is today or has passed, everything still missing is due at once; a reached target needs Rp0.
- Phase 4: the badge compares the saved amount with a straight line from Rp0 on the day the plan was made to the target on its date, in whole months: `sesuai_rencana`, `tertinggal` (also when the date has passed), `tercapai`. In the checklist a month counts as done when any contribution was made in it.
- Phase 4: a plan's `saved_amount` is kept in step with its `setoran` rows (create, edit, delete, type change), never below zero, and can also be set by hand. The source Pos Dana of a plan cannot change once it has contributions. A deposit to a plan cannot be moved to another plan or fund; delete it and record it again.
- Phase 4: the warning "plans need more than the Pos Dana receives" compares with what the fund received this month, or last month while this month has no income yet; with no income in either month no warning is given.
- Phase 4: dashboard `sisa` = pemasukan - pengeluaran - setoran of the month; transfers are counted in neither. `mood` is null until Phase 5.
- Phase 4: `POST /api/income-reminders/{id}/received` moves a reminder to its next date that is not in the past (a daily reminder nine days late lands on today). Month ends are clamped (31 January becomes 28 February, and stays the 28th after that).
- Phase 4: `GET/PUT /api/settings` cover the mood thresholds (3 and 7 days; Disiplin below 60 is sedih, below 40 marah) and the mascot pack name. AI provider, model, data folder, and port stay in `.env` and are shown read-only; no key is ever returned. The pack name is not checked against installed packs until Phase 5.
- Phase 4: `GET /api/tips/links` shows an entry only when its URL starts with `https://`; `BUBU_CONTENT_DIR` (default `content/`) says where `links.json` is. Endpoints added beyond build spec 8: `POST /api/strategies/reset`, `GET/DELETE /api/transactions/{id}/allocation`, `GET /api/allocations/export`, `GET /api/life-plans/{id}`, `POST /api/life-plans/{id}/contributions`, `POST /api/income-reminders/{id}/received`, `DELETE /api/income-reminders/{id}`, `POST /api/transactions`, `DELETE /api/transactions/{id}`, `GET /api/settings`.
- Phase 4: kickoff row 9 also names a CSV export of transactions and a backup download; the phase task lists only the allocation ledger export, so those two are left for the settings screen (Phase 6 or 7).
- Phase 4 review fixes (H1): a fund key means something only inside one strategy version. When a version is replaced, the fund key of every expense category under it is recorded in `settings` as `strategy.catmap.<id>` (no schema change). A fund for a date in an earlier version (edit, back-dated record, import of an old statement, categorization, a rule applied to old rows) is worked out from that record. A category made after the record, and a version replaced before this fix (no record), are traced back through the stored key maps in reverse; when several old funds were merged into one, the fund with the same purpose wins (Dana Lain reads back as Uang Hijau), then the largest. An edit that changes neither the type nor the category of an expense keeps the fund already on the row while its date stays in the same version.
- Phase 4 review fixes (H1): a deposit keeps the fund it was recorded against when it is edited; when its date moves to another version the fund is translated between the two versions. A contribution recorded today for a day in an earlier version draws from the fund that stood for the plan's fund then. Category mappings are not restored when the user returns to a template used before: Zakat stays under Uang Hijau after Sederhana and back (as logged above), but expenses dated in the first 3 Warna Uang months keep Uang Emas.
- Phase 4 review fixes (H2): the figures of a month use only the version that covers it. Rows dated in the month count under the key stored on them. The opening balance is built version by version: each version's net is added under its own keys, and at each change of version the balances move one step to the funds that replace the old ones. A fund that returns after an absence starts from Rp0 plus what it receives from then on; what it held before the absence stays with the fund it was mapped to (Uang Emas, through Dana Lain, ends in Uang Hijau). A balance that is moved into a fund that resets monthly is forgotten at that fund's next month end, like the rest of that fund.
- Phase 4 review fixes (M1, M2, M4): the plan warning counts what last month received for the funds that replace that month's funds today. A dropped fund key that the request does not name first follows the maps of the versions saved since the key was last in use (also a version replaced in the same month), then the request's map, then purpose and the largest fund. A fund sent without `key` keeps the key of the current fund with the same name (letter case ignored); only a new name gets a new key.
- Phase 5: a "record" (Kenyang, streak) is one row per day in `daily_checkins`, written on the day the user did the recording: `POST /api/transactions`, a plan contribution, an import that added at least one new transaction (upload, confirmed mapping, inbox watcher, CLI), or `POST /api/checkins`. The date written on a transaction does not count, so importing an old statement feeds Bubu today and no past day can be filled in afterwards. Editing, categorizing, or deleting a transaction is not a record, and neither is importing a file that brings nothing new. The watcher and the CLI use this machine's date.
- Phase 5: `POST /api/checkins` is always for today (no date field); kind defaults to `no_transaction_today`. A day that already has a record stays `recorded`. It answers with the check-in and the new mood.
- Phase 5: streak = consecutive days with a check-in row, ending today. While today has no record yet the streak that reached yesterday stays visible; it becomes 0 once a whole day has passed without a record.
- Phase 5: Kenyang = 100 minus 100/`marah_days` per day without a record, rounded down (defaults: 86, 72, 58, ... and 0 from day 7). On a fresh install with no record ever, the days are counted from the first time the mood was read (setting `mood.started_on`), so a new user starts senang and Bubu gets hungry only after 3 days of an empty book. The same holds for a database that has transactions from before this phase but no check-ins.
- Phase 5: Disiplin = 100 at the start of each month, minus 1 point per percent that a Pos Dana is over its money (carry-in plus this month's allocation), at most 45 per Pos Dana; minus 10 per active plan with no contribution last month and none this month (at most 30; a plan made this month is not counted); plus 5 per plan paid into this month (at most 15); kept between 0 and 100. A Pos Dana with no money to measure against (nothing allocated this month and nothing carried in) gives no penalty, so recording expenses before the first income is not punished.
- Phase 5: Darurat transactions are left out of every Disiplin penalty: they are not counted as used, and what they took out of a carry-over Pos Dana in earlier months is added back before the comparison. Flagging or unflagging a transaction therefore changes Disiplin on the next read. A missed plan contribution is still counted in a month with an emergency (waiving it would make an emergency raise Disiplin).
- Phase 5: mood = the worse of the two rules (days without a record; Disiplin against the settings thresholds). One record always lifts a mood that was caused by days without a record; a mood caused by Disiplin below the threshold stays until the month's figures improve (KICKOFF conflict 11).
- Phase 5: `GET /api/mood` and the `mood` field of `GET /api/dashboard` are always about today, whichever month the dashboard shows. Besides mood, meters, streak, and at most 3 reasons (`code`, `tone`, `text`), the answer has `message` (speech bubble, fixed per day), `support` (kind line when the month has a Darurat transaction), `expression` (`peduli` when senang with an emergency, `waspada` when a Pos Dana or plan is the worry and Bubu is fed, else the mood), and `mascot` with asset URLs.
- Phase 5: milestones: `celebrations` lists, per plan that is not archived, the highest of 25/50/75/100 percent reached and not yet shown. The frontend shows it and calls `POST /api/mood/celebrations/seen` (`plan_id`, `percent`; not in build spec 8); the highest shown step is kept in setting `mood.milestone.<plan id>`, so a milestone is not celebrated twice even when the progress drops and comes back.
- Phase 5: `mood_snapshots` gets one row on the first read of a day and one more row each time the mood changes that day; while the mood is the same, the newest row of the day is updated in place when a meter, the streak, or the reasons change. Reading the mood therefore writes to the database.
- Phase 5: mascot pack manifest (`mascots/<id>/manifest.json`): `name`, `author`, `description`, `version`, `assets` (key to file name; `senang`, `sedih`, `marah` required; `peduli`, `waspada`, `santai`, `hero`, `avatar` and any other key optional), `messages` (key to a line or a list of lines, `{nama}` is replaced by the pack name). Unknown fields are ignored. Missing optional assets use a mood picture (`waspada`: sedih, the others: senang; in the mood answer: the current mood). Files must be plain names inside the pack folder with extension svg, png, webp, jpg, jpeg, or gif; a pack without three usable mood files is skipped. The pack id is the folder name (`a-z`, `0-9`, `-`, `_`).
- Phase 5: pack assets are served by `GET /api/mascots/{id}/assets/{file}` (not in build spec 8), only for file names the manifest declares; SVG files get a `Content-Security-Policy` that blocks scripts. `PUT /api/settings` now refuses a `mascot_pack` that is not installed; when the chosen pack disappears the app uses `bubu`, and with no pack at all `mascot` is null. The folder can be moved with `BUBU_MASCOTS_DIR`.
- Phase 5: the `bubu` pack `author` is "BubuBook" (no artist is named in the design reference); the WebP files are copies of `docs/design-reference/.../assets/bubu-*.webp`. `bububook-logo.webp` is a brand mark, not a mascot asset, and stays in `frontend/src/assets/`.
- Phase 5: reasons, speech-bubble lines, and celebration texts are written as the mascot's own voice in Bahasa Indonesia; nothing is attributed to Coach Ferra Trisiana.
- Phase 5 (review M1): a Pos Dana that carries a debt in from an earlier month is measured against this month's money only: Disiplin uses `budget = max(carry-in, 0) + this month's allocation`. The old overspend cost Disiplin in its own month and is not counted again; money really left over from earlier months still counts. The Pos Dana balance shown to the user is unchanged (the debt is still carried there).
- Phase 5 (review H1): any manifest that cannot be read or checked (deep nesting, a path that cannot be resolved) makes the pack skipped with one warning; it is never an error for the user.
- Phase 5 (review M4): work with no request behind it (inbox watcher, CLI import) takes the check-in day from `services/checkins.current_day()`, this machine's date; tests replace that one function.
- Phase 5 (review M3): backend tests copy a template SQLite file (real migrations and real seed, run once per test session) instead of migrating per test. Each test still has its own database file. `test_migrations.py` keeps its own `engine` fixture that runs the migrations every time, and tests that call `create_app(settings)` themselves still start on an empty data folder.
- Phase 5 (review M2): not fixed in the fix round. An index on `transactions.is_emergency` needs a migration and a check of the query plan on both databases; the dashboard stays within the PRD's 1 second at 50.000 rows, so it is left for a later phase.
- Phase 6: Pengaturan "export and backup": the backend has no backup or transaction export endpoint (only `GET /api/allocations/export`). The screen links that CSV, builds a transaction CSV in the browser from `GET /api/transactions` (pages of 500; cells that start with `=`, `+`, `-`, `@` are made plain text), and explains the manual backup (close the app, copy the data folder). No backup download is faked; a real one is left for a later phase. The AI provider, data folder, and port are shown read-only as `GET /api/settings` reports them (they are set in `.env`).
- Phase 6: Pengaturan also lists accounts and adds one (name, type, institution), since no other screen creates an account after onboarding. The theme (light/dark) is a per-browser preference in localStorage, not a backend setting.
- Phase 6: Onboarding has four steps (meet Bubu; 3 Warna Uang in three cards; keep or adjust the split, templates included; first account, which may be skipped). The fourth fund has no card of its own because the PRD asks for three cards: card 3 holds Uang Biru and Uang Hijau. The cards state only the PRD table (names, percentages, purposes) plus the credit line. "First run" = this browser has no `bububook.onboarded` flag and the book has no account and no transaction; finishing or skipping sets the flag.
- Phase 6: Tips Keuangan shows one card per link that `GET /api/tips/links` returns with a non-empty `http(s)` URL; anything else is hidden. `content/links.json` ships with empty URLs (the channel addresses are an open PRD question), so the page shows only Bubu's note until the owner fills them in. The "links need internet" note is always shown rather than tied to `navigator.onLine`, which is unreliable for a local app. The page makes one request, to the local backend.
- Phase 6: Detail Rencana shows a reached milestone (25/50/75/100%) from `GET /api/mood` as a gold callout; `Hore!` calls `POST /api/mood/celebrations/seen`, after which the backend no longer lists it (the same mechanism as on Beranda, so it is celebrated once across both screens).
- Phase 6: design screens `28-profile` (display name, language, currency, time zone) and `29-ai-settings` (editable endpoint and model) are followed for layout only: the PRD has no profile, and the AI provider is configured in `.env`, so Pengaturan shows it read-only.
- Phase 6 review fixes: the one-line Pos Dana row of the strategy editor depends on the width of the editor (a container query at 520px), not of the window, because the editor sits in half-width cards and in Onboarding. Below that the "Bawa sisa" check and "Hapus" go to a second line. The name column keeps at least 140px on one line.
- Phase 6 review fixes: the three KPI cards of Beranda (and of the import result) stay side by side only from 441px to 520px; at 440px and below they stack at the normal size, and a KPI amount wraps instead of being clipped. The 441px threshold is where a ten-million amount fits at the 15px size.
- Phase 6 review fixes: in the dark theme the active or hovered chip and sidebar item keep the light background and dark text of the design (the design reference has no dark rule for them).
- Phase 6 review fixes: with a suffix (`rb`, `jt`, ...) a dot is only a thousands separator: `1.500rb` is Rp1.500.000, and `1.5jt` is refused (the comma form `1,5jt` still works), because a guess could save an amount a thousand times off.
- Phase 6 review fixes: a 422 from the backend is shown as `Isian "<field>" belum pas...` with the field named through `id.errors.fields`; the English Pydantic text is never shown. Date inputs carry `min="1970-01-01"` and `max="2999-12-31"`; a typed date outside it still reaches the backend and gets that message.
- Phase 6 review fixes: Beranda loads the three newest transactions with a second request (`GET /api/transactions?limit=3`); when it fails the card shows its empty line and the dashboard is unaffected. The import result keeps its sentence under the three KPI cards; "Perlu dicek" shows `skipped_count`.
- Phase 6 review fixes: M3 (managing rules and category mapping from the UI) is deferred: it is a new screen section with five endpoints, not a small fix.
- Phase 7: Docker could not be run on the build machine (CLI present, daemon stopped, and starting it was not allowed). `Dockerfile` and `docker-compose.yml` were written without a build; checked instead: `docker compose config`, every COPY path, the `uv sync --locked --no-dev` resolution (dry run), and the same single process started locally with a scratch data folder (health, frontend, a record, backup, restart, record still there). The real check is `bash scripts/docker-check.sh`, also the `docker` job in CI; neither has run yet.
- Phase 7: `uv.lock` was behind `pyproject.toml` since Phase 3 (`httpx2` not recorded, `httpx` still listed as a dev dependency), so `uv sync --locked` in CI and in the image would have refused it. It was refreshed with `uv lock` (three packages removed, no version changed), and a test now compares the two files.
- Phase 7: the image uses `python:3.12-slim` (the spec's Python) and `node:24-slim` for the frontend build stage; development and all local test runs were on Python 3.14 and Node 26. uv in the image is pinned to the version used here (0.13.9).
- Phase 7: the image installs the project in place (editable, `/app/backend`), not as a wheel, because the app locates `backend/alembic`, `frontend/dist`, `content/`, and `mascots/` relative to the repo root. `/app` belongs to root and is read-only for the app user (`bubu`, uid 1000); only the volume at `/data` is writable.
- Phase 7: compose publishes `127.0.0.1:${BUBU_PORT:-8787}` and has no switch to publish wider: the MVP has no login. The README gives three safe ways to reach a VPS install (SSH tunnel, private network or VPN, reverse proxy with authentication) and no proxy configuration, since none could be tested here.
- Phase 7: with Docker, `BUBU_DATA_DIR` and `BUBU_HOST` from `.env` are not used (fixed to `/data` and `0.0.0.0` inside the container), `BUBU_PORT` is the port on the host, and `OLLAMA_BASE_URL` defaults to `http://host.docker.internal:11434` (compose adds that host name). `.env.example` now leaves `OLLAMA_BASE_URL` commented out so that copying it does not point the container at itself.
- Phase 7: backup (kickoff row 9, PRD F8) is `GET /api/backup`: one consistent SQLite file made with the driver's backup API, named `bububook-cadangan-YYYY-MM-DD.db`. It holds the database only; the original statement files in `processed/` and `failed/` are not in it (the README says to copy the data folder for those). There is no restore endpoint: restoring is replacing `bububook.db` while the app is stopped, which keeps a destructive action out of an app without login. A database that is not SQLite gets a 400 with a message.
- Phase 7 (review phase 2, M6, the deferred part): a request that announces more than 26 MB in Content-Length is refused with 413 before the body is read. A chunked request without Content-Length still reaches the streamed 25 MB check of the upload endpoint. The read-only, row-limited XLSX reader stays deferred.
- Phase 7: the README states no license ("belum ditentukan") and no channel URL; the clone address is the repo named in the build spec (`motiolabs-space/bububook`). The credit is the single line from the kickoff notes.
- Phase 7: the Docker restore command in the README (`docker compose run --rm --no-deps -T bububook sh -c 'cat > /data/bububook.db' < file`) and the Node 24 build stage are untested for the same reason as the image itself.
