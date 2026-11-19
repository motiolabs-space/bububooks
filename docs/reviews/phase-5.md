# Review: Phase 5 (Mood engine and mascot packs)

Branch `phase-5`, commits `phase-4-done..4c76ba5`. Reviewed against `docs/PRD.md` (F6
meters, mood table, rules 1 to 6; F7; section 8 performance target) and
`docs/BUBUBOOK_BUILD.md` (7.4, 7.5, section 10 Phase 5). No source code was changed. No
network was called. Every probe ran through the project `.venv` against the real API
(`TestClient`, date pinned through `get_today`) on scratch databases and scratch mascot
folders in a temp folder; `data/` and `mascots/` were never touched. No script inside
`docs/design-reference/` was run.

Not rerun: the whole of `scripts/verify.sh` (the orchestrator's run passed with 784
tests). Run by the reviewer: `ruff check`, `ruff format --check`, `mypy` (all PASS),
`test_mood.py` + `test_mascots.py` (66 passed), `test_dashboard.py` (11 passed),
`test_plans.py` + `test_transactions_api.py` (69 passed, on this branch and on
`phase-4-done` in a temporary worktree, removed afterwards).

## Acceptance checks (run by the reviewer)

| Check | Result | Evidence |
|---|---|---|
| 7 days without records gives `marah` | PASS | Probe: record on day 0, then days 1, 2: senang (Kenyang 86, 72); days 3, 6: sedih (58, 15); days 7, 8: marah (0). Same mood on `GET /api/mood` and in `GET /api/dashboard`. Day 2 senang follows KICKOFF conflict 10. |
| One new record lifts the mood on the next read | PASS | Marah on day 8, `POST /api/checkins` (`no_transaction_today`) answers senang, Kenyang 100, streak 1. Marah again 7 days later; a back-dated transaction recorded that day gives senang on the next read. An import of old rows does the same (test read and run). |
| Emergency transactions never lower Disiplin | PASS | Rp5.000.000 Darurat against a Rp600.000 Pos Dana: Disiplin 100, expression `peduli`, reason `emergency`, support line present. Rp1 normal spending beside it: still 100. Rp600.001 normal spending beside it: 99 (only the normal Rp1 over counts). A Darurat of last month in a carry-over fund and in a monthly-reset fund costs nothing this month. Flag and unflag move Disiplin on the next read. |
| Disiplin thresholds 39, 40, 59, 60 | PASS | Crafted overspends: 60 senang, 59 sedih, 40 sedih, 39 marah. With settings 85/80 a Disiplin of 80 is sedih; with 90/81 it is marah. Bad thresholds (0 days, equal days, 101, -1) are refused with 422. |
| Day thresholds from settings | PASS | Test read and run (1 and 2 days). |
| Streak | PASS | Five days of alternating records and `no_transaction_today`: streak 5; next day without a record yet: still 5; one day later: 0; a check-in then: 1. Back-dated rows fill no past day. A clock moved backwards does not break anything. |
| Missed and made plan contributions | PASS | Five old plans, none paid: 70 (cap 30). Four paid this month: back to 100 (bonus cap 15). A plan made this month is not counted (but see L3). Archived plans ignored. |
| Milestones 25/50/75/100 shown once | PASS | 249.999 of 1.000.000: nothing; +1: 25. Marked seen: gone. Dropping below 50 by deleting a deposit and reaching 50 again: not offered twice. Two steps at once: only the highest. 100 cannot be marked ahead; a lower step marked later does not hide a higher one. |
| Concurrent reads | PASS | 24 parallel `GET /api/mood` and `GET /api/dashboard` on a fresh and on a used database: no error, one snapshot row, one `mood.started_on`. The check-in race path (row appears between check and insert) keeps the surrounding work. |
| Mascot packs | FAIL (H1) | Three-mood SVG pack loads with fallbacks; wrong types, missing files, `../`, `..\`, absolute paths, Windows device names (`con.png`), `.html`, `manifest.json` as an asset, oversized manifest, upper-case id: all skipped or dropped without an error. Asset endpoint: 404 for undeclared files, encoded traversal, NTFS stream names, NUL, trailing dot or space, other case; SVG is served with `nosniff` and a sandboxing CSP. A deeply nested manifest crashes the endpoints (H1). |
| `bubu` pack uses the design artwork | PASS | All eight `mascots/bubu/*.webp` are byte-identical to the files in `docs/design-reference/`; `sedih` maps to `bubu-lapar.webp` as documented. |
| Data leaving the machine, raw statement content in logs | PASS | No network client in the new modules; the new log lines carry only a pack id, an import id, and an exception type. |
| Invented formats, URLs, Coach Ferra content | PASS | No URL or handle added. Reasons, bubble lines, and celebration texts are Bubu's own voice, warm, and none shames the user; nothing is attributed to Coach Ferra Trisiana. |
| PostgreSQL portability | PASS by reading (not run) | Only portable SQLAlchemy: `LIKE` prefix, `CASE` inside `SUM`, `.is_(True)`, savepoints, grouped columns only. The snapshot lock is in-process only (L6). |
| Money math | PASS | Overspend points are `over * 100 // budget` on integer rupiah; milestone progress is integer basis points; no float anywhere in `services/mood.py`. |
| Dashboard under 1 second with 50.000 transactions | PASS | Same 50.000-row import on both tags, back to back: dashboard median 0,080 s on `phase-4-done`, 0,135 s on `phase-5`; `GET /api/mood` 0,122 s. Under machine load the Phase 5 dashboard was seen at 0,51 s. See M2. |

## Why the test suite is slow

It is not Phase 5 code. The same two older test files take the same time on both tags
on this machine: 69 tests in 113 s on `phase-4-done`, 104 s on `phase-5` (about 1,5 s per
test). The time is in fixture setup, not in the tests: every test that uses `client`
starts the whole app, which runs all migrations on a fresh SQLite file (0,7 to 1,5 s
each, measured; 238 SQLite statements). With roughly 700 client tests that alone is 10 to
20 minutes when the disk is slow. The machine speed itself moved by a factor of 3 to 5
during this review (the same 50.000-row import took 17 s, 28 s, 65 s, and 87 s), which
is the difference between "about 3 minutes" in the report and the orchestrator's 23
minutes. Phase 5 adds 66 tests (85 s here) and about 55 ms to a dashboard read at 50.000
rows; inserts and imports are not slower (one check-in row per request, 17,5 s against
19,3 s for the 50.000-row import). Suggestions are in M3.

## CRITICAL

None.

## HIGH

### H1. A deeply nested `manifest.json` crashes the mascot, mood, and dashboard endpoints

File: `backend/bububook/services/mascots.py`, lines 132 to 138 (`load_pack`), reached
from line 172 (`list_packs`), 181 to 183 (`active_pack`), and 193 (`asset_path`).

`json.loads` raises `RecursionError` on deep nesting, and `load_pack` only catches
`OSError` and `ValueError`. A manifest of 200 KB of `[` (under the 256 KB limit) was
enough. Measured with a scratch mascot folder:

- any pack in the folder with such a manifest, active or not: `GET /api/mascots` answers
  500, `PUT /api/settings` with that pack answers 500, the asset endpoint for it
  answers 500;
- when the manifest of the active pack (or of `bubu`, the fallback) becomes like that,
  for example through a pack update: `GET /api/mood` and `GET /api/dashboard` answer 500,
  so the home screen is gone until someone removes the folder by hand.

Packs are files from other people, and the phase requires that a broken or malicious
manifest cannot take the app down.

Suggested fix: in `load_pack` wrap reading and validating in one guard that also covers
`RecursionError` (for example `except (OSError, ValueError, RecursionError)`, or a
broad `except Exception` with the same warning and `return None`), and include the
`_asset_file` calls in it, since `Path.resolve()` can also raise. Add a test with
`"[" * 200_000` and one with nested objects under `assets`, asserting `load_pack` is
`None`, `list_packs` still lists the good packs, and `/api/mood` still answers 200 when
that pack is the chosen one.

## MEDIUM

### M1. With an old debt in a carry-over Pos Dana, any spending costs the full 45 points

File: `backend/bububook/services/mood.py`, lines 127 to 133 (`fund_penalty`) and 176 to
186 (`_fund_overs`).

Probe: October overspends Uang Merah by Rp1.400.000 (penalized in October). November
income arrives (Rp600.000 to Uang Merah), nothing spent: Disiplin 100. Then one expense
of Rp1.000: Disiplin 55 and Bubu is sedih. The budget is carry-in plus allocation, which
is below zero, so `fund_penalty` returns the cap for any amount. This is not
"proportional to overspend" (build spec 7.4), punishes last month's overspend again
although "Disiplin starts at 100 for the month", and jumps from 100 to 55 for Rp1.000.
`test_disiplin_starts_at_100_again_next_month` only checks the month before any
spending.

Suggested fix: measure this month's spending against this month's money. For example,
when the carried amount is negative use `budget = max(carried, 0) + fund.allocated`, or
keep the debt in the budget but compute the points from this month's own overspend
(`over * 100 // max(fund.allocated, 1)`), so Rp1.000 over costs 1 point. Add a test for
"old debt, small spending this month" and log the choice in ASSUMPTIONS.

### M2. Every mood read scans all earlier spending rows, and the 50.000-row check has less room

File: `backend/bububook/services/mood.py`, lines 136 to 161 (`_emergency_before`) and
245 to 253 (emergency count); `backend/tests/test_dashboard.py`, lines 163 to 173.

`_emergency_before` sums Darurat spending of every month before this one on each read
of the mood (dashboard, mood endpoint, check-in answer). `is_emergency` has no index, so
SQLite walks every spending row of the whole history (`SEARCH transactions USING INDEX
ix_transactions_type_date (type=? AND date<?)`, then a temp B-tree). At 50.000 rows this
is about 55 ms of a 135 ms dashboard (80 ms before this phase); it grows with the
history, and `GET /api/dashboard?month=<other month>` also computes the fund summary a
second time. Still under the PRD's 1 second, so not HIGH, but the timing test
(`min(timings) < 1.0` on the wall clock) now has about half the room it had and was
seen at 0,5 s per read when the machine was busy.

Suggested fix: add a migration with a partial or plain index that serves the query
(for example on `(is_emergency, date)`), or fold the "Darurat before this month" sum
into the opening-balance aggregation that `fund_summary` already runs, so the history is
read once. Keep the answer cached per request when the dashboard month is not today's
month.

### M3. Test time: every test pays for a full app start, also the pure ones

File: `backend/tests/test_mood.py`, lines 21 to 23 (autouse `_today(client)`);
`backend/tests/conftest.py`, lines 87 to 90 (`client`) and 93 to 102 (`engine`).

The autouse fixture in `test_mood.py` builds the app for all 12 parametrized pure-rule
tests (`kenyang_for`, `fund_penalty`), about 1 s each for nothing. More generally each
`client` test migrates a new database from zero (see "Why the test suite is slow").
This is test time only.

Suggested fix: make `_today` non-autouse (or request it only in the tests that take
`client`), and in `conftest.py` build one migrated and seeded template database per
session and copy the file for each test (`shutil.copy` into `tmp_path`), which removes
most of the per-test second. Correct the report line "784 passed (about 3 minutes)".

### M4. Gaps in the tests for the mood boundaries and for check-ins outside a request

File: `backend/tests/test_mood.py`, lines 397 to 406 and 172 to 180;
`backend/bububook/services/checkins.py`, line 46.

- Disiplin is only asserted as `< 40`; no test pins 39, 40, 59, 60, and no test changes
  `disiplin_sedih` / `disiplin_marah` in the settings (only the day thresholds are
  tested). The reviewer's probes pass, but a later off-by-one would not be caught.
- The inbox watcher and the CLI write the check-in with `date.today()` (`today or
  date.today()`); no test covers that an import through them feeds Bubu, and the
  service default silently reads the clock for any caller that forgets `today`.
- No test for the missed-plan cap (30), the bonus cap (15), a back-dated contribution,
  or a milestone that drops and returns.

Suggested fix: add the four boundary cases through the API (two funds are needed for 40
and 39), a settings test for the Disiplin thresholds, and a watcher or CLI test that
passes a clock in (give `import_path` callers an injectable `today` provider, or
monkeypatch one function such as `checkins.current_day`) and asserts the row in
`daily_checkins`.

## LOW

### L1. A manifest saved as "UTF-8 with BOM" is refused

File: `backend/bububook/services/mascots.py`, line 135. `read_text(encoding="utf-8")`
plus `json.loads` fails on a byte order mark, which some Windows editors write; the
pack is skipped with "manifest cannot be read". Suggested fix: read with
`encoding="utf-8-sig"`, and add a test.

### L2. Packs are read from disk again on every request, and a broken pack logs every time

File: `backend/bububook/services/mascots.py`, lines 126 to 162; callers in
`services/mood.py` line 675 and `api/mood.py` lines 96 and 121. Each mood read, each
dashboard read, and each picture request parses the manifest and resolves up to eight
paths; a broken pack in the folder writes a warning on every `GET /api/mascots`.
Suggested fix: cache `load_pack` by `(path, manifest mtime, size)` and log a broken pack
once per change.

### L3. "A plan made this month" is decided on the UTC date of `created_at`

File: `backend/bububook/services/mood.py`, line 223. Probe: a plan created on 1 December
at 03:00 WIB is stored as 30 November 20:00 UTC, so it counts as an old plan and costs
10 points (`plan_missed`) from its first day and for the rest of December, until a
deposit is made. Suggested fix: compare in local time
(`plan.created_at.astimezone().date()`), or store the creation day taken from `today`
on the plan.

### L4. The wall-clock timing assertion of the 50.000-row test

File: `backend/tests/test_dashboard.py`, lines 163 to 173. The assertion depends on the
machine's speed at that moment (see M2). Not new in this phase, but the mood engine now
runs inside the timed call. Suggested fix: also assert a count of SQL statements or of
rows read (an event listener on the engine), and keep the 1 second check as a loose
upper bound.

### L5. `GET` requests write

File: `backend/bububook/services/mood.py`, lines 446 to 460 (`_started_on`) and 513 to
548 (`remember`). `GET /api/mood` and `GET /api/dashboard` insert or update a snapshot,
and the first read stores `mood.started_on`; `remember` commits while holding
`_SNAPSHOT_LOCK`. Logged in the report and in ASSUMPTIONS, and safe in the probes; it
does mean a read-only database or a backup copy opened read-only cannot show the
dashboard. Suggested fix: catch a failed snapshot write, roll back, and still answer.

### L6. The snapshot lock holds only inside one process

File: `backend/bububook/services/mood.py`, lines 59 and 520. With PostgreSQL and more
than one worker two readers can both insert the first snapshot of the day (there is no
unique constraint, so it is a duplicate row, not an error). Already named in the report.
Suggested fix when multi-process becomes real: pick the newest row per day when reading
history, or take a row lock (`SELECT ... FOR UPDATE` on a per-day key).

### L7. Report details

File: `docs/reports/phase-5.md`. "pytest: 784 passed (about 3 minutes)" does not match
the orchestrator's 23 minutes (see above; machine speed, not code). The report lists
real artwork in place of the build spec's "placeholder SVGs"; that is decided in
KICKOFF and DESIGN_NOTES and is not a finding.

## Notes (not findings)

- A mood caused by Disiplin below the threshold is not lifted by one record (KICKOFF
  conflict 11, logged). The PRD acceptance sentence is met for the no-record cause.
- Missing plan contributions still count in a month with a Darurat transaction (logged).
- A Darurat-flagged `setoran` counts as a plan contribution and shows the supportive
  line; harmless.
- Pack messages and names are plain text from a third party; the Phase 6 frontend must
  render them as text, never as HTML.

VERDICT: FIX

## Fixes applied

Fix round on branch `phase-5`, after the review. `bash scripts/verify.sh` passes; pytest:
801 passed in 110 s on the passing run (261 s on a run with the machine under load) (784 tests and about 23 minutes before).

| Finding | Status | What was done, or why not |
|---|---|---|
| H1 deeply nested manifest crashes the endpoints | FIXED | `load_pack` reads and checks the manifest inside one guard (`OSError`, `ValueError`, `RecursionError`, `MemoryError`), including the asset path checks and the messages; the pack is skipped with a warning. Tests: `"[" * 200_000`, nested objects under `assets`, nested lists under `messages`, a path that cannot be resolved; `/api/mascots`, `/api/mood`, `/api/dashboard`, the asset endpoint, and `PUT /api/settings` keep answering when the chosen pack or `bubu` turns into such a manifest. |
| M1 old debt in a carry-over Pos Dana costs the full 45 points | FIXED | `budget = max(carried, 0) + allocated`: this month's spending is measured against this month's money plus what was really left over. Rp1.000 after an old debt costs nothing, Rp1.000 over this month's money costs 1 point. Tests added; logged in ASSUMPTIONS. |
| M2 every mood read scans all earlier spending rows | DEFERRED | Needs a new index with a migration, or a rewrite of the opening-balance aggregation, and a check of the query plan on SQLite and PostgreSQL. Not small, and the dashboard is within the PRD's 1 second at 50.000 rows. Logged in ASSUMPTIONS. |
| M3 test time | FIXED | `test_mood.py` no longer starts an app for the pure-rule tests. `conftest.py` runs the real migrations and the real seed once per session into template files; `client`, `app_settings`, `engine`, and `session` start from a copy in the test's own `tmp_path`. `test_migrations.py` has its own `engine` that migrates every time, and tests that call `create_app(settings)` themselves (first start, seed, watcher in the app) still start on an empty folder. No test was removed or weakened. The report line about the pytest time is corrected. |
| M4 gaps in the tests | FIXED | Added: Disiplin 60, 59, 40, 39 through the API; `disiplin_sedih` / `disiplin_marah` from the settings; the missed-plan cap (30) and the bonus cap (15); a back-dated contribution; a milestone that drops and returns. `checkins.current_day()` is the one place that reads the clock outside a request; a watcher test and a CLI test replace it and assert the row in `daily_checkins`. |
| L1 manifest with a BOM | DEFERRED | LOW: left alone in this round. |
| L2 packs read from disk on every request | DEFERRED | LOW: left alone in this round. |
| L3 "plan made this month" uses the UTC date | DEFERRED | LOW: left alone in this round. |
| L4 wall-clock assertion of the 50.000-row test | DEFERRED | LOW: left alone in this round. |
| L5 `GET` requests write | DEFERRED | LOW: left alone in this round. |
| L6 snapshot lock is in-process only | DEFERRED | LOW: left alone in this round. |
| L7 report details | DEFERRED | LOW: left alone, except the pytest time line, which M3 asked to correct. |
