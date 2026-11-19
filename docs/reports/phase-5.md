# Phase 5 report: mood engine and mascot packs

Branch `phase-5`. Backend only; the screens are Phase 6.

## What was built

**Mascot pack (`mascots/bubu/`, `services/mascots.py`)**
- The `bubu` pack uses the artwork from the design reference (copies of the eight
  `bubu-*.webp` files) instead of placeholder SVGs. `manifest.json` maps `senang`,
  `sedih` (the hungry cat, there is no sedih artwork), `marah`, and the optional
  `peduli`, `waspada`, `santai`, `hero`, `avatar`, plus speech-bubble lines per mood.
- Loader: a pack is `mascots/<id>/manifest.json` with `name`, `author`, `assets`, and
  optional `messages`. Only the three mood assets are required; SVG, PNG, WebP, JPG,
  and GIF are accepted; unknown fields are ignored; missing optional assets fall back
  to a mood picture. A pack without three usable mood files is skipped.
- `BUBU_MASCOTS_DIR` moves the folder (default `./mascots`).

**Check-ins (`services/checkins.py`)**
- One row per day in `daily_checkins`. Written on the day the user did the recording:
  manual transaction, plan contribution, an import that added new rows (upload,
  mapping confirmation, watcher, CLI), or `POST /api/checkins`.
- The date on a transaction never counts, so an old statement feeds Bubu today and no
  past day can be filled in. `recorded` is never downgraded to `no_transaction_today`.

**Mood engine (`services/mood.py`)**
- Kenyang: 100 on a day with a record, drops evenly, 0 on the marah day.
- Disiplin: 100 each month; minus overspent Pos Dana in proportion (cap 45 each),
  minus plans with no contribution (10 each, cap 30), plus contributions this month
  (5 each, cap 15). Darurat transactions are left out of every penalty, including what
  they took from a carry-over fund in earlier months.
- Mood: the worse of the days rule and the Disiplin rule; thresholds come from the
  settings (3 and 7 days, 60 and 40).
- Streak: consecutive days with a record; yesterday's streak stays visible until
  today ends, then 0.
- Top 3 reasons in Bahasa Indonesia in the mascot's own voice, a speech-bubble line
  fixed per day, a supportive line when the month has a Darurat transaction, and an
  `expression` hint (`peduli`, `waspada`) for the picture.
- Plan milestones at 25, 50, 75, 100 percent: listed until the frontend marks them as
  seen.
- `mood_snapshots`: one row per day plus one per change of mood; the newest row of the
  day follows the meters. Portable SQLAlchemy only, no migration needed.
- `today` is always an argument; nothing reads the clock.

**API**
- `GET /api/mood`, and the `mood` field of `GET /api/dashboard` (was null).
- `POST /api/checkins` (today only; answers with the check-in and the new mood).
- `POST /api/mood/celebrations/seen` (not in build spec 8).
- `GET /api/mascots` (packs, active pack, asset URLs with fallbacks applied).
- `GET /api/mascots/{id}/assets/{file}` (not in build spec 8): serves only file names
  the manifest declares, image types only, `nosniff`, and a script-blocking CSP on SVG.
- `PUT /api/settings` now refuses a mascot pack that is not installed.

**Tests** (66 new: `test_mood.py`, `test_mascots.py`; `test_dashboard.py` updated)

## Acceptance checks

| Check (build spec, Phase 5) | Result | Test |
|---|---|---|
| 7 days without records gives `marah` | PASS | `test_seven_days_without_a_record_is_marah_and_one_record_lifts_it`, `test_days_without_a_record_walk_through_the_moods` |
| One new record lifts the mood (next read, mood endpoint and dashboard) | PASS | same test; also after 200 days and by check-in or import |
| Emergency transactions never lower Disiplin | PASS | `test_emergency_transactions_never_lower_disiplin`, `test_an_emergency_of_last_month_does_not_cost_disiplin_this_month` |
| Kenyang and Disiplin meters, streak, check-ins | PASS | `test_mood.py` |
| Pack loader, `bubu` pack with three moods | PASS | `test_mascots.py` (real artwork instead of placeholders, as decided in DESIGN_NOTES) |

## Verify

`bash scripts/verify.sh`: VERIFY OK, exit 0.
- backend: ruff check, ruff format --check, mypy: PASS; pytest: 784 passed (about 3 minutes on a quiet machine, 23 minutes in the orchestrator's run; after the review fixes: 801 passed in 110 s on the passing run (261 s on a run with the machine under load))
- frontend: eslint, prettier, typecheck: PASS; vitest: 3 passed; build: PASS

## Skipped or uncertain

- No frontend work (Phase 6): the mood component, "Bubu eating", and showing the
  celebrations are not built. `frontend/` is unchanged.
- No README section on making a mascot pack (Phase 7). The format is in the
  `services/mascots.py` docstring and in `docs/ASSUMPTIONS.md`.
- The Disiplin point values (45, 10, 5 and their caps) and the Kenyang curve are my
  choice; the spec only says "proportional". They are constants in `services/mood.py`,
  not settings.
- A mood caused by low Disiplin is not lifted by one record (only the days rule is);
  this follows KICKOFF conflict 11.
- A missed plan contribution still counts in a month with an emergency.
- Reading the mood writes (snapshot, `mood.started_on`). Two readers at once are
  serialized with an in-process lock, which holds only for the single-process setup.
- A database with transactions from before this phase has no check-ins: Bubu starts
  senang there and counts days from the first read.
- The watcher and the CLI use the machine's date for the check-in (no request to take
  "today" from); this path has no pinned-date test.
- The snapshot lock change landed in the commit titled "docs: record phase 5
  assumptions and conventions".
- Open MEDIUM and LOW findings from earlier reviews were left as they are.
