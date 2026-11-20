# Triage of the LOW review findings

Date: 2026-11-20. Branch `low-fixes` (on top of `review-fixes`). No code was changed.

Every LOW finding of `docs/reviews/phase-0.md` to `phase-7.md` is listed here once (93
in total, the 19 design mismatches D1 to D19 of Phase 6 included), with its status in
the code as it stands today. Each one was checked against the current files, not
against the review text.

Status:

- `open`: still true, and fixable without the owner. The note is the intended fix.
- `done`: already fixed by a later round. The note says where.
- `owner`: needs a decision or a resource only the owner has, or the fix would go
  against the PRD or a decision recorded in `docs/DECISIONS.md` / `docs/ASSUMPTIONS.md`.
- `wontfix`: wrong, obsolete, or not worth the risk. The note says why.

Ids follow the numbering of each review: `P<phase>-L<n>`, and `P6-D<n>` for the design
mismatches. A finding sits in the group of its main change. The groups share no file;
a finding that also needs a file of another group is marked **cross-group**.

Totals: 72 open, 10 done, 5 owner, 6 wontfix.

| Group | open | done | owner | wontfix | Total |
|---|---|---|---|---|---|
| backend | 35 | 5 | 4 | 2 | 46 |
| frontend | 27 | 2 | 0 | 4 | 33 |
| docs-packaging | 10 | 3 | 1 | 0 | 14 |

Two findings look more serious than LOW on a second look: `P0-L7` (the access log
writes search text, against the "never log" rule) and `P7-L1` (a restore over a
left-over journal can damage the restored database). `P1-L3` is worth doing before
the next migration is written.

## backend

Files under `backend/` only.

| Id | Finding | Files | Status | Note |
|---|---|---|---|---|
| P0-L1 | Health test depends on the caller's shell environment | `backend/tests/conftest.py` | done | The autouse `clean_environment` fixture removes every `BUBU_*`, `ANTHROPIC_API_KEY`, and `OLLAMA_BASE_URL`. |
| P0-L2 | Traversal test asks for one encoded form only | `backend/tests/test_frontend_serving.py` | fixed | `fix: keep query strings out of the access log ...`: eight encoded forms and an absolute path; 404 or exactly the shell. |
| P0-L3 | Gaps in the CLI tests | `backend/tests/test_cli.py` | fixed | `fix: keep query strings out of the access log ...`: tests for `BUBU_PORT` without `--port`, `doctor` with a built frontend, and `python -m bububook`. |
| P0-L4 | `start` banner always says `localhost` and does not warn on a public bind | `backend/bububook/cli.py` | fixed | `fix: keep query strings out of the access log ...`: the banner prints the real address; one warning line when it is not loopback. |
| P0-L5 | `--port` is not range-checked | `backend/bububook/cli.py` | fixed | `fix: keep query strings out of the access log ...`: `--port` is 1 to 65535 (exit code 2 otherwise). |
| P0-L6 | API key is a plain `str` in the settings | `backend/bububook/core/settings.py`, `backend/bububook/ai/` (where the key is read) | fixed | `fix: keep query strings out of the access log ...`: `SecretStr`, read with `get_secret_value()` in `build_provider`. |
| P0-L7 | Uvicorn access log records query strings | `backend/bububook/cli.py`, `backend/bububook/core/logging.py` | fixed | `fix: keep query strings out of the access log ...`: the access log stays, a filter on `uvicorn.access` (set by `create_app`) cuts every query string. Tested against a real Uvicorn server and tried on a live instance. |
| P0-L9 | `REPO_ROOT` assumes a source checkout | `backend/bububook/core/settings.py` | done | Settled in Phase 7 as the finding asked: the image installs the project in place (editable) and `test_packaging.py` checks the runtime folders. |
| P0-L11 | `HEAD /` returns 405 | `backend/bububook/main.py` | fixed | `fix: keep query strings out of the access log ...`: `GET` and `HEAD` on the frontend route. |
| P1-L1 | Account numbers of four digits or fewer are stored unmasked | `backend/bububook/schemas/accounts.py`, `backend/tests/test_accounts_api.py` | fixed | `fix: mask short account numbers and keep the fallback categories`: `1234` is stored as `*234`; a value that already holds `*` loses nothing more. In ASSUMPTIONS. |
| P1-L2 | `parent_id: 0` is treated as "no parent" | `backend/bububook/services/categories.py`, `backend/bububook/schemas/categories.py` | wontfix | Kept on purpose in the review-fixes round (`ParentId` is `ge=0`, commented "0 still means no parent"); harmless, and changing it now breaks an accepted request. |
| P1-L3 | A failed migration can leave a half-built SQLite database | `backend/bububook/core/db.py`, `backend/bububook/core/migrations.py` | fixed | `fix: make migrations all or nothing ...`: done for the migration connection only (`core/migrations.migration_connection`: explicit `BEGIN`, foreign keys off and checked before the commit), also for the `alembic` command. The recipe for every connection was not applied, see ASSUMPTIONS: read transactions would hold locks and concurrent requests could fail with "database is locked". |
| P1-L4 | The SQLite URL is built in several places | `backend/bububook/core/settings.py`, `backend/bububook/main.py`, `backend/bububook/cli.py`, `backend/alembic/env.py` | fixed | `fix: keep query strings out of the access log ...`: `Settings.database_url`, used by the app, the CLI, and `alembic/env.py`. |
| P1-L5 | No database-level range checks on percent and meter columns | `backend/bububook/models/tables.py`, `backend/alembic/versions/` | fixed | `fix: make migrations all or nothing ...`: migration `0006` (clamps odd rows first, then the three CHECK constraints). |
| P1-L6 | Sibling name uniqueness is enforced only in the service | `backend/bububook/services/categories.py` | wontfix | The finding itself asks for no fix; ASSUMPTIONS (open findings round, Phase 1 M2) records that no key column was added for a single-user app. |
| P1-L7 | The fallback category `Lainnya` can be deleted | `backend/bububook/services/categories.py` | fixed | `fix: mask short account numbers and keep the fallback categories`: 409 for the two fallback categories; a renamed one is an ordinary category. In ASSUMPTIONS. |
| P1-L8 | Test gaps (seed mapping, session rollback, account text) | `backend/tests/test_seed.py`, `backend/tests/test_accounts_api.py`, `backend/tests/test_categories_api.py` | fixed | `fix: mask short account numbers and keep the fallback categories`: tests for the fund purposes of PRD F2, the rollback of `get_session`, and account text left as typed. |
| P2-L1 | Two-digit years always add 2000 (`05-Jan-99` gives 2099) | `backend/bububook/parsers/values.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: more than one year ahead of today means 19xx. |
| P2-L2 | A date column that proves both orders keeps `day_first` and skips the rest silently | `backend/bububook/parsers/generic_csv.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: confidence 0.5 when both orders are proven, so the file waits. |
| P2-L3 | A data row with two role words is taken as the header in a file without one | `backend/bububook/parsers/generic_csv.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: a row with a date or an amount in it is skipped as a header. |
| P2-L4 | A file not readable within 30 seconds is dropped from the watcher queue | `backend/bububook/services/watcher.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: back to the end of the queue, at most 20 waits. |
| P2-L5 | `_IMPORT_LOCK` is per process: CLI and server can race | `backend/bububook/cli.py`, `backend/bububook/services/imports.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: `OSError` is one line in the CLI; staging copies younger than a minute are kept. |
| P2-L6 | A failed move leaves a `pending` record without its file | `backend/bububook/services/imports.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: the import is marked failed with a message and can be tried again. |
| P2-L7 | The remembered account is stored by id and ids can be reused | `backend/bububook/services/accounts.py`, `backend/bububook/services/imports.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: `imports.forget_account` in `delete_account`. |
| P2-L8 | `safe_filename` keeps a trailing dot and turns non-ASCII letters into `_` | `backend/bububook/services/imports.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: `display_filename` for the history (any alphabet), `safe_filename` for the disk (ASCII); both drop trailing dots and spaces. |
| P2-L9 | An integer XLSX cell had no bound | `backend/bububook/parsers/values.py` | done | Fixed with Phase 2 M5 (amounts beyond 10^13 are refused). |
| P2-L10 | PDF pages after the 200th are ignored without a message | `backend/bububook/parsers/pdf_text.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: `ParseError` above `MAX_PAGES`. |
| P2-L11 | `GET /api/imports` returns at most 200 rows with no paging | `backend/bububook/api/imports.py`, `backend/bububook/services/imports.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: `limit` (1 to 500, default 200) and `offset`. |
| P2-L12 | Direction column plus `negate_amount` flips the sign twice | `backend/bububook/parsers/generic_csv.py` | fixed | `fix: close the import LOW findings of the Phase 2 review`: `negate_amount` is skipped for a row whose sign came from the direction column. |
| P3-L1 | Category names leave the machine with every categorization call | `backend/bububook/services/categorize.py`, `backend/bububook/ai/base.py` | fixed | `fix: close the AI and rule LOW findings of the Phase 3 review`: `ai.base.categories_for` keeps the kinds that fit the amounts of the batch. |
| P3-L2 | A long AI run holds the import lock and the request | `backend/bububook/ai/anthropic_provider.py`, `backend/bububook/services/imports.py` | fixed | `fix: close the AI and rule LOW findings of the Phase 3 review`: `max_retries=1` on the client. The AI step stays inside the import lock (ASSUMPTIONS, Phase 3). |
| P3-L3 | A rule may match everything (`.*`, `x\|`) and is applied at once | `backend/bububook/services/categorize.py`, `backend/bububook/services/rules.py` | fixed | `fix: close the AI and rule LOW findings of the Phase 3 review`: refused when a rule is created (422). A rule stored earlier keeps working, see ASSUMPTIONS. |
| P3-L4 | `extract_json_object` takes first `{` to last `}` | `backend/bububook/ai/base.py` | fixed | `fix: close the AI and rule LOW findings of the Phase 3 review`: `json_objects` tries each `{`; the first object of the agreed shape is used. |
| P4-L1 | A plan contribution that is retyped loses its plan for good | `backend/bububook/schemas/transactions.py`, `backend/bububook/services/transactions.py` | owner | ASSUMPTIONS (Phase 4) records the rule: a deposit cannot be moved to a plan, "delete it and record it again". |
| P4-L2 | The `saved_amount` clamp at zero hides drift | `backend/bububook/services/transactions.py`, `backend/bububook/services/plans.py` | owner | ASSUMPTIONS (Phase 4) records "never below zero, and can also be set by hand"; a separate figure for manual changes is a product decision. |
| P4-L3 | The ledger CSV export holds only the income splits | `backend/bububook/services/funds.py` | fixed | `fix: close the ledger, mascot, and mood LOW findings of Phases 4 and 5`: a second part in the CSV, one line per Pos Dana per month (opening, allocated, used, closing). |
| P4-L4 | The 50.000-row test is a wall-clock assertion | `backend/tests/test_dashboard.py` | fixed | `fix: close the ledger, mascot, and mood LOW findings of Phases 4 and 5`: one dashboard read is at most 60 SQL statements (30 today) and writes nothing; the 1 second check stays. |
| P4-L5 | Plan badge mixes UTC and local dates | `backend/bububook/services/plans.py` | done | Fixed with E2E B4 (`core.db.local_date`). |
| P4-L6 | PostgreSQL was read, not run | `backend/tests/` | owner | Needs a PostgreSQL server (same as Phase 1 M5). |
| P5-L1 | A manifest saved as "UTF-8 with BOM" is refused | `backend/bububook/services/mascots.py` | fixed | `fix: close the ledger, mascot, and mood LOW findings of Phases 4 and 5`: `utf-8-sig`, with a test. |
| P5-L2 | Packs are read from disk on every request; a broken pack logs every time | `backend/bububook/services/mascots.py` | fixed | `fix: close the ledger, mascot, and mood LOW findings of Phases 4 and 5`: the parsed manifest is remembered by path, modification time, and size; a broken pack is logged once per change. The files a manifest names are still checked on every call (that check protects the asset endpoint). |
| P5-L3 | "A plan made this month" used the UTC date | `backend/bububook/services/mood.py` | done | Fixed with E2E B4 (`local_date(plan.created_at)`). |
| P5-L4 | Wall-clock timing assertion, now with the mood engine inside | `backend/tests/test_dashboard.py` | fixed | `fix: close the ledger, mascot, and mood LOW findings of Phases 4 and 5`: same change as P4-L4. |
| P5-L5 | `GET` requests write, so a read-only database cannot show the dashboard | `backend/bububook/services/mood.py` | fixed | `fix: close the ledger, mascot, and mood LOW findings of Phases 4 and 5`: a failed snapshot or `mood.started_on` write is rolled back and the read is answered. |
| P5-L6 | The snapshot lock holds only inside one process | `backend/bububook/services/mood.py` | owner | Matters only with PostgreSQL and several workers, which cannot be run here; the app is one process by design. |
| P7-L10 | Body limit answers a malformed `Content-Length` with the upload message | `backend/bububook/core/limits.py` | fixed | `fix: keep query strings out of the access log ...`: 400 with its own message, 413 only for the size. Behind Uvicorn the server itself refuses such a request first (also 400). |

## frontend

Files under `frontend/src/` only.

| Id | Finding | Files | Status | Note |
|---|---|---|---|---|
| P0-L12 | Header logo is a 118 kB image shown at 38 px | `frontend/src/assets/bububook-logo.webp` | done | Since Phase 6 M4 the brand mark is the mascot pack's avatar. The logo file is no longer imported anywhere and can be deleted. |
| P6-L1 | `1,5` is accepted and rounded to Rp2 | `frontend/src/lib/money.ts`, `frontend/src/lib/money.test.ts` | fixed | Only `,0` or `,00` may follow the comma of a plain amount; `1,5` is refused. Tests in `money.test.ts`. |
| P6-L2 | `amount * percent` passes 2^53 above about Rp900 miliar | `frontend/src/lib/money.ts` | fixed | The product is split (`whole * percent + floor(rest * percent / 10000)`); checked against BigInt in a test. |
| P6-L3 | Split preview uses the active strategy, not the one of the transaction date | `frontend/src/pages/CatatTransaksi.tsx`, `frontend/src/i18n/id.ts` | fixed | A line under the preview says it follows today's strategy when the date is in another month. |
| P6-L4 | Template percentages print `33.33` with a dot | `frontend/src/components/StrategyEditor.tsx` | fixed | `formatPercentInput`; test with a 33,33 template. |
| P6-L5 | Import history listed the UTC day | `frontend/src/pages/Impor.tsx` | done | Fixed with E2E B4 (`formatTimestamp`). |
| P6-L6 | Header-row select offers rows 1 to 10 only | `frontend/src/pages/Impor.tsx` | fixed | The guessed row is added as an option when it is above 10; test with row 15. |
| P6-L7 | Pengaturan can add an account but not rename or delete one | `frontend/src/pages/Pengaturan.tsx`, `frontend/src/api/endpoints.ts`, `frontend/src/i18n/id.ts` | fixed | Rename and delete (asked once more) in each account row; the backend's 409 message is shown in the row. `updateAccount`, `deleteAccount` added. |
| P6-L8 | With a Darurat expense the bubble and the support line say the same sentence | `frontend/src/mascot/MoodCard.tsx` | fixed | The support line drops the sentences the bubble already says (the backend's two texts share one sentence, not the whole line). |
| P6-L9 | An English `"Not Found"` detail would be shown as is | `frontend/src/api/client.ts`, `frontend/src/i18n/id.ts` | fixed | A 404 with the detail `Not Found` shows `id.errors.notFound`; a 404 message of the backend itself is kept. |
| P6-L10 | Leftover `// @@sections` marker | `frontend/src/i18n/id.ts` | fixed | Marker deleted. |
| P6-L11 | Missing frontend tests | `frontend/src/pages/` (new `Pendapatan.test.tsx`), `frontend/src/lib/money.test.ts` | fixed | New `Pendapatan.test.tsx` (edit, cancel, refused edit, delete, `Sudah diterima`); plain `1,5` in `money.test.ts`. |
| P6-L12 | A stale tab fails on a missing lazy chunk | `frontend/src/App.tsx` | fixed | `components/LoadBoundary.tsx` around the lazy `DetailRencana` route offers a reload; tested with a lazy import that fails. |
| P6-L13 | Estimate and milestone amounts are computed in the browser | `frontend/src/pages/DetailRencana.tsx` | fixed | Integer math, rounded up to the first rupiah that reaches the step (matches the backend's `progress_bp`); logged in ASSUMPTIONS. |
| P6-D1 | Double focus ring on inputs (gold outline plus green ring) | `frontend/src/index.css` | fixed | `.input:focus-visible { outline: none }`; the green ring stays. |
| P6-D2 | Dark theme gives the round sidebar avatar a 16px radius | `frontend/src/index.css` | fixed | Selector split; the dark sidebar avatar stays round. |
| P6-D3 | `.milestone .num` is 38px / 10px, design has 34px | `frontend/src/index.css` | fixed | 34px, font size inherited. |
| P6-D4 | Chart box 230px flat, design 210px with a gradient | `frontend/src/index.css` | fixed | 210px and the gradient in the light theme; `--color-paper` in the dark theme. |
| P6-D5 | `.grid-3.keep-3` hides `.kpi-icon` and uses an 8px gap | `frontend/src/index.css` | wontfix | Settled with H3: the compact row now exists only from 441px to 520px, a choice recorded in ASSUMPTIONS (Phase 6 review fixes). |
| P6-D6 | `.callout.rose` gained a border and a text color | `frontend/src/index.css` | fixed | Background only; the text is the callout's own dark green. |
| P6-D7 | Theme tabs pushed off-centre by `.tabs { margin-bottom: 16px }` | `frontend/src/pages/Pengaturan.tsx`, `frontend/src/index.css` | fixed | `.settings-row .tabs { margin-bottom: 0 }`. |
| P6-D8 | The `santai` image on Tips Keuangan shows as a cream box | `frontend/src/pages/TipsKeuangan.tsx` | fixed | New `.bubu-note` class: multiply on a light card, normal blend and 16px radius in the dark theme. |
| P6-D9 | `Beri makan Bubu` appears twice on Beranda | `frontend/src/pages/Beranda.tsx` | fixed | The heading button is gone; the hero keeps it. |
| P6-D10 | Empty `<label>` above the Darurat check | `frontend/src/pages/CatatTransaksi.tsx` | fixed | `.check` sits in a plain `.field` div. |
| P6-D11 | Row of grey source pills under the drop zone was dropped | `frontend/src/pages/Impor.tsx`, `frontend/src/i18n/id.ts` | fixed | Gray pills CSV, XLSX, PDF under the drop zone; no bank names (ASSUMPTIONS). |
| P6-D12 | Strategi Alokasi shows bar rows plus a table, not one card per Pos Dana | `frontend/src/pages/StrategiAlokasi.tsx` | wontfix | The review calls it optional and the screen has no design of its own; the layout was just stabilised at 360px (E2E B2). |
| P6-D13 | Pencatatan Alokasi has no KPI trio on top | `frontend/src/pages/PencatatanAlokasi.tsx`, `frontend/src/i18n/id.ts` | fixed | Pemasukan, Dialokasikan, Terpakai as three `Kpi` cards on top. |
| P6-D14 | Plan icon is fixed to two emoji | `frontend/src/pages/RencanaKeuangan.tsx` | wontfix | An icon per plan needs a new column, a migration, and a picker; guessing it from the name is not worth it. |
| P6-D15 | Milestone rows have no title, only the amount | `frontend/src/pages/DetailRencana.tsx`, `frontend/src/i18n/id.ts` | fixed | A title per step (design wording for 25, 50, 75; `Sampai di tujuan` for 100) with the amount in muted text. |
| P6-D16 | Pengaturan: `<code>` is unstyled; storage KPI row dropped | `frontend/src/index.css` | fixed | `code` is small monospace on a soft background, in both themes. The KPI row stays out. |
| P6-D17 | Two "finish" buttons on the last onboarding step | `frontend/src/pages/Onboarding.tsx` | fixed | The stepper row no longer has a second finish button; save or skip in the account form. |
| P6-D18 | Default Recharts tooltip in the dark theme | `frontend/src/components/PlanCharts.tsx` | fixed | `contentStyle`, `labelStyle`, `itemStyle` from the theme tokens. |
| P6-D19 | 13px is set on `html`, so `rem` and Tailwind spacing shrink | `frontend/src/index.css` | wontfix | Moving it to `body` rescales every rem-based size on all screens, which were tuned and checked at this base. |

## docs-packaging

`README.md`, `CONTRIBUTING.md`, `.env.example`, `Dockerfile`, compose files,
`.dockerignore`, `scripts/`, `.github/workflows/`, `pyproject.toml`, `uv.lock`,
`frontend/package.json`, and `docs/reports/`.

| Id | Finding | Files | Status | Note |
|---|---|---|---|---|
| P0-L8 | `.env.example` does not list every supported variable | `.env.example` | fixed | `BUBU_FRONTEND_DIST` added as a commented line with its default. |
| P0-L10 | README stated the wrong minimum Node version | `README.md`, `frontend/package.json` | done | Fixed with Phase 7 M4 (real range in README, CONTRIBUTING, and `engines.node`). |
| P0-L13 | CI actions are pinned to tags, `uv` is unpinned, and CI has never run | `.github/workflows/ci.yml` | fixed | CI installs `uv==0.13.9` (same as the Dockerfile and `uv.lock`); a comment says when to pin the action tags to a SHA. The first CI run is still the owner's: nothing is pushed. |
| P3-L5 | Dependency floor `anthropic>=1.0` is looser than what was tested | `pyproject.toml`, `uv.lock` | fixed | `anthropic>=2.10`, `uv.lock` regenerated (the locked version stays 2.10.0); `uv lock --check` and `test_packaging.py` pass. |
| P5-L7 | Phase 5 report: pytest time line | `docs/reports/phase-5.md` | done | Corrected in the Phase 5 fix round; the artwork remark was never a finding. |
| P7-L1 | Restore instructions ignore a left-over rollback journal | `README.md` | fixed | README part done: stop, replace `bububook.db`, delete `bububook.db-journal`, `-wal`, `-shm`, start; bash, PowerShell, and the Docker volume. Laptop steps run for real on a scratch data folder; the Docker command was not run (no daemon). **cross-group**: the hint in `frontend/src/i18n/id.ts` belongs to the frontend group. |
| P7-L2 | Two README command blocks fail in Windows PowerShell 5.1 | `README.md` | fixed | PowerShell variant of the update block and `curl.exe -o` for the backup download (`curl.exe` run in Windows PowerShell 5.1). |
| P7-L3 | `santai` is documented as a message key but never used | `README.md` | fixed | `santai` removed from the message keys; it stays an asset key. |
| P7-L4 | `.dockerignore` kept only a root-level `.env` out | `.dockerignore` | done | Fixed with Phase 7 M5 (`**/.env`, `**/.env.*`). |
| P7-L5 | `docker-check.sh` replaces the image tag of a real install and leaves the image behind | `docker-compose.yml`, `scripts/docker-check.sh` | fixed | `image: ${BUBU_IMAGE:-bububook:local}`, the script exports `BUBU_IMAGE=bububook-check:local` and cleans up with `down --rmi all` (`--rmi local` skips a tagged image; see ASSUMPTIONS). Checked with `docker compose config` and `bash -n` only: no daemon, the script itself was not run. |
| P7-L6 | The CI `docker` job has no time limit | `.github/workflows/ci.yml` | fixed | `timeout-minutes: 20` on the `docker` job. Not run: CI has never run. |
| P7-L7 | "status harus healthy" right after `up`; a silent restart loop | `README.md` | fixed | README says about half a minute, explains `health: starting`, and points to `docker compose logs` for `restarting`. |
| P7-L8 | Ollama notes for Docker are incomplete | `README.md` | fixed | Both conditions added under "AI itu opsional", with a pointer from the `OLLAMA_BASE_URL` row. |
| P7-L9 | "sumber terbuka" without a license | `README.md` | owner | The wording follows the PRD and the license is decision 1 in `docs/DECISIONS.md`, still blank. |
