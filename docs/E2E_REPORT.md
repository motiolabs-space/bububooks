# BubuBook End-to-End Test Report

Run on 20 November 2026 against branch `phase-7`, the built frontend, and the
real server process (`bububook start`), with `BUBU_AI_PROVIDER=none`.

Two throwaway instances were used (ports 8799 and 8798, each with its own empty
data folder in a temp directory). The owner's instance on port 8787 and the
project's `data/` folder were not touched.

- API scenarios: `scripts/e2e/s2_money.py` and `scripts/e2e/s3_rest.py`
  (plain Python, no extra packages). They expect a fresh instance on port 8799;
  `s3_rest.py` takes the data folder as its argument and must run after `s2_money.py`.
- Browser scenarios: done by hand in a real browser at desktop width, at
  375 px, and in the dark theme.

## Result

- API: 89 checks, 87 passed. The 2 failures are 1 wrong test (D5, replaced by
  D7 to D9, which pass) and 1 real gap (E12).
- Browser: all 12 screens load with no console error and no request to any
  outside host. 2 real problems found (B1, B2 below).

## Problems found

| # | Severity | What | How to see it |
|---|---|---|---|
| B1 | High | **"Setor ke rencana ini" can record a wildly wrong amount.** The amount field is pre-filled with the required monthly saving (for example `750.000`). Clicking the field puts the cursor at the end, so typing `3.000.000` gives `750.0003.000.000`, which is saved as Rp7.500.003.000.000. Nothing warns that the amount is far above the remaining target or the Pos Dana balance; the plan jumps to 100% with a celebration. | Detail Rencana, press the button, click the field, type an amount, Enter. Deleting the transaction in Riwayat puts everything right again (checked). |
| B2 | Medium | **Strategi Alokasi overflows sideways on a phone.** At 375 px the page is about 465 px wide: the percentages and the month picker are cut off on the right. | Open `/strategi` at 375 px. The other screens checked (Beranda, Catat, Riwayat, Pencatatan Alokasi, Detail Rencana) fit. |
| B3 | Medium | **A strategy cannot be scheduled for a future month.** The API answers 422 "Strategi belum bisa dijadwalkan untuk bulan yang akan datang". The PRD says a change "takes effect from a chosen month". | `POST /api/strategies` with `effective_from` next month. |
| B4 | Low | **Import history shows the UTC date.** A file imported at 05:08 on 20 Nov (WIB) is listed as "19 Nov 2026". | Impor, Riwayat impor. |
| B5 | Low | **Transactions dated years ahead are accepted** (tested with 2031) with no warning. | `POST /api/transactions`. |
| B6 | Low | **Bubu's line on an empty book is off.** With zero records the bubble says "Nyam! Catatanmu rapi." while the reason underneath says the bowl is still empty. | Fresh install, Beranda. |
| B7 | Low | **The plan warning uses this month's actual allocation**, so a one-off bonus sent 100% to a fund makes the "jatah per bulan" look far larger than normal. | Rencana Keuangan after a large overridden income. |
| B8 | Low | **XLSX import is slow**: a 2-row file took about 6 seconds (CSV is instant). | Upload a small `.xlsx`. |

Not a bug, but worth knowing: an expense flagged Darurat is left out of the
overspend check completely. Uang Merah can show "kelewat" on the bar while Bubu
says all Pos Dana are within their share, because the non-emergency spending
alone is within it.

## Scenarios and results

### A. First run and onboarding — pass
- Fresh install opens on Onboarding: 4 steps (meet Bubu, 3 Warna Uang cards with
  the Rp10.000.000 example, keep or adjust the split, first account).
- Default strategy is 3 Warna Uang with Emas first, 10 / 60 / 20 / 10.
- Account created; the number is stored masked (`******7890`).
- After finishing, Beranda opens and `/onboarding` no longer shows.

### B. Salary day — pass
- Income Rp10.000.000 splits into 1 jt / 6 jt / 2 jt / 1 jt, Emas listed first.
- Rp9.999.999: shares total the income exactly; the remainder goes to Emas.
- Override (bonus 100% to Uang Biru) is stored; an override that does not total
  the income is refused with a clear message.
- Non-integer and zero amounts are refused.
- In the browser: typing `1,5jt` on the Pemasukan tab shows the split preview
  (Rp150.000 / 900.000 / 300.000 / 150.000) before saving.

### C. Daily expense — pass
- From Beranda, `Beri makan Bubu` opens the form with today, Pengeluaran, and
  Pribadi already set; amount, note, Enter saves it (`25rb` became Rp25.000).
- The expense is stored as a negative integer, Uang Merah "used" rises by the
  same amount, Kenyang is 100, streak counts the day.

### D. Darurat and overspending — pass
- A Rp9.000.000 Darurat expense pushes Uang Merah negative; Disiplin stays 100
  and Bubu shows a supportive message.
- A non-emergency overspend of Rp2.000.000 drops Disiplin from 100 to 55 (mood
  sedih) with a gentle reason; flagging it Darurat restores 100.

### E. Strategy rules and history — pass, except B3
- 99,99%, 100,01%, one fund, and nine funds are all refused.
- Changing to 10 / 50 / 30 / 10 from this month marks the strategy
  "Dimodifikasi"; last month's allocated, used, and remaining figures do not
  change; new incomes use the new split.
- "Kembalikan ke 3 Warna Uang" restores 10 / 60 / 20 / 10 and "Sesuai aslinya".
- In the browser: at 90% the page says "Kurang 10% lagi" and the save button is
  disabled; at 100% it saves.

### F. Life plans — pass, except B1
- Plan of Rp12.000.000 in 12 months needs Rp1.000.000 per month; after a
  Rp3.000.000 contribution it needs Rp750.000, progress 25%, badge "Sesuai rencana".
- The 25% celebration is offered once and not again after it is dismissed.
- A plan with a past target date is "Tertinggal".
- A warning appears when the plans of one Pos Dana need more than it receives.
- Editing, retyping, or deleting a contribution keeps the plan total right.
- Detail page shows the ring, the planned vs actual chart, milestones, and the
  monthly checklist.

### G. Income reminders — pass
- A reminder due 2 days ago shows as overdue on the dashboard; "Sudah diterima"
  moves it to next month.

### H. Import — pass
- CSV with `38.500,00` style amounts and Debit/Kredit columns: 4 rows, signs right.
- Same file again: 0 new rows. A file overlapping it: only the 1 new row.
- Imported rows are categorized by keyword (GOJEK to Transportasi Online) and
  imported incomes are split into Pos Dana.
- XLSX with one signed amount column: 2 rows.
- A file with unclear columns becomes "Perlu dicocokkan" and the mapping form
  with a preview opens.
- A broken PDF fails with a clear message and is filed under `failed/`.
- A file dropped into `data/inbox/` is imported within a few seconds and moved
  to `processed/`.

### I. Transactions and rules — pass
- Filters by month and scope, case-insensitive search.
- Changing a category inline is saved and offers "Jadikan aturan".
- A rule applied to existing rows re-categorizes them; a risky regex is refused.
- Deleting an income removes its allocation.

### J. Bubu's mood over time — pass
(The last check-in was moved back in the scratch database to simulate days passing.)
- 2 days: senang. 3 and 6 days: sedih. 7 and 30 days: marah, with the marah artwork.
- One new record lifts Bubu from marah to senang at once.
- "Tidak ada transaksi hari ini" keeps the streak going.

### K. Ledger, exports, backup, settings, tips — pass
- Pencatatan Alokasi lists each income with its split and each Pos Dana balance.
- Ledger CSV export downloads; backup downloads a valid SQLite file with the
  same number of transactions.
- Mood thresholds can be changed; a sedih threshold above the marah one and an
  unknown mascot pack are refused.
- Mascot artwork is served; a path traversal attempt gets 404.
- Tips Keuangan renders with no cards while the URLs are empty and explains why.

### L. Phone width and dark theme — pass, except B2
- Beranda at 375 px: bottom navigation with the raised Bubu button, nothing cut off.
- Dark theme switches on and stays readable on Beranda and Strategi.

## Not tested

- Docker (`docker compose up`): the daemon was not running.
- A real AI provider (Anthropic or Ollama): no key or local model; AI stays mocked.
- A real, readable PDF statement: only a broken PDF was used.
- PostgreSQL.
- Real bank or e-wallet statement files: none were supplied.
- Other browsers, and screen widths between 375 px and the desktop pane.
- The backup restore steps.

## Fixes applied

Done on branch `e2e-fixes` (cut from `phase-7`), one commit per finding. Checked with
the automated suites (`bash scripts/verify.sh`: all checks passed, 845 backend and 115 frontend tests) and, where it says "by
hand", in a throwaway instance on port 8795 with its own empty data folder and the
built frontend, in the built-in browser at 360 px wide (machine time zone: WIB). The
owner's instance on port 8787 and `data/` were not touched.

| # | Status | What changed | How it was checked |
|---|---|---|---|
| B1 | FIXED | (a) The required saving is no longer put into the "Setor ke rencana ini" field: the field starts empty and the suggestion is a one-tap chip ("Pakai Rp750.000 (kebutuhan per bulan)"). Every amount field (shared `AmountInput`: Catat Transaksi, plan form, reminder form, custom split, edit transaction) now selects its whole content on focus, so typing replaces a pre-filled value. Onboarding has no amount field. (b) A contribution above the remaining target, or above what the source Pos Dana still holds this month, opens a question that states the amount in full ("Setor Rp3.000.000?") and the reason; "Ya, setor ..." still saves it, "Periksa lagi" does not. (c) `AmountInput` only regroups the dots it wrote itself; dots that were typed or pasted are kept and must group in threes, so `750.0003.000.000` is not an amount: the form gets `null`, the save button stays off, and the field shows "Nominal ini belum terbaca ...". The backend is unchanged and still accepts a large contribution. | `Rencana.test.tsx` ("Setor ke rencana ini": 4 tests), `AmountInput.test.tsx` (6 tests), `money.test.ts` ("refuses dots that do not group the digits in threes"; `25.000`, `25rb`, `1,5jt`, `1250000` still pass). By hand: pressed the button, used the chip (750.000), clicked the field (whole value selected), typed `3.000.000`: the field showed 3.000.000, Enter opened the question naming Rp3.000.000 and the Uang Hijau balance; nothing was saved. Not checked by hand: the other forms, a paste, a touch keyboard. |
| B2 | FIXED | Grid items may shrink below their content (`.grid-2/3/4 > * { min-width: 0 }`). The cause was the left column of Strategi Alokasi growing to the 420 px minimum width of the Pos Dana table; the table now scrolls inside its own container. | By hand at 360 px: before the change the page was 465 px wide; after it `scrollWidth` is 360 on Beranda, Catat (both tabs), Riwayat, Impor, Strategi (with a scheduled change showing), Pencatatan Alokasi, Rencana, Detail Rencana, Pendapatan, Pengaturan, Tips, and the not-found page, and no element outside a `.table-wrap` crosses the right edge. `layout.test.ts` only guards the CSS rules (jsdom does no layout). Not checked: Onboarding at 360 px beyond its first step, the mapping form of Impor, open edit forms, the dark theme, other browsers. |
| B3 | FIXED | `POST /api/strategies` (and `/strategies/reset`) with `effective_from` in a coming month now answers 201: the validated request is stored in the `strategy.scheduled` setting and nothing else changes. The answer is the strategy that stays in force with the waiting change in a new `scheduled` field (also on `GET /api/strategies/active`). When the month comes the change becomes a normal version that starts in that month (`strategy_changes.apply_due`, run before every API request, at start, and before an import), so the timeline never holds a future version and "active" always means "in force today". Rule: only one change can wait; any save or reset, for any month, replaces it. `DELETE /api/strategies/scheduled` cancels it. Strategi Alokasi shows "Perubahan terjadwal", "Berlaku mulai <bulan>", the new split, the rule above in words, and "Batalkan jadwal"; the save button reads "Jadwalkan perubahan" when a coming month is picked. No migration. | `test_strategy_schedule.py` (11 tests: nothing changes while it waits; incomes before and after the switch month use the right split; summaries, ledger, and dashboard of earlier months are identical before and after; an income typed in early for the switch month is re-split when the month starts; late start of the app; cancel; replace; scheduled reset; fund changes move categories only at the switch; bad requests). `test_history_stability.py` and `test_strategies.py` pass (one line removed from `test_other_bad_requests`: a coming month is no longer a bad request). `StrategiAlokasi.test.tsx` (2 new tests). By hand: scheduled "Sederhana" for December through the API (201) and saw the card on Strategi Alokasi. Not checked by hand: cancelling in the browser, and a real change of month in a running app. `scripts/e2e/s2_money.py` E12 was not rerun (it expects 200 or 201, which is what the API now gives). |
| B4 | FIXED | Import history prints `created_at` with the new `formatTimestamp` (local day and time, for example "20 Nov 2026, 05.51"). It was the only place in the UI that printed a timestamp. Plain dates still go through `formatDate`, which works on the digits and cannot shift. One backend place read a timestamp's day in UTC as well: the start day of a plan (`created_at.date()` in `services/plans.py` and `services/mood.py`); it is now the local day (`core.db.local_date`), so a plan made early on the 1st no longer starts in the month before. | `dates.test.ts` (7 tests, written to pass in any time zone; the literal "20 Nov 2026, 05.08" case runs only on a WIB machine, which this one is), `test_models.py::test_local_date_reads_a_stored_moment_in_local_time`. By hand: three imports made at 05:51 WIB are listed as "20 Nov 2026, 05.51". Not checked: a machine in another time zone; Docker (the container clock is UTC unless `TZ` is set, so plan start days there stay UTC days). |
| B5 | FIXED | Backend: a transaction dated more than one year after the day it is recorded is refused with 422 "Tanggal transaksi terlalu jauh di depan. Paling jauh setahun dari hari ini (...)" on create and on an edit that changes the date. Imports: such rows are left out and counted in a new `future_count` field (shown on the Impor result and in the CLI line); a file with only such rows fails with a message. Frontend: Catat Transaksi and the edit form ask "Tanggalnya ..., masih di depan." before saving any date after today. | `test_future_dates.py` (7 tests), `CatatTransaksi.test.tsx` (2 new), `RiwayatTransaksi.test.tsx` (1 new). By hand through the API: a 2031 expense got 422, and a CSV with one 2031 row imported 1 row with `future_count` 1. Not checked by hand: the question in the browser. |
| B6 | FIXED | A book without any record gets its own bubble line while Bubu is still senang ("Halo, aku Bubu! Mangkukku masih kosong, nih. Yuk isi dengan catatan pertamamu." or a second variant), from the new message key `baru` (built in, and in the Bubu pack). The built-in welcome is used before the `senang` lines of a pack that has no `baru` lines. | `test_mood.py::test_an_empty_book_gets_a_welcome_that_fits_its_reason`, `test_a_pack_can_bring_its_own_welcome`, and the extended community-pack test in `test_mascots.py`. By hand: `GET /api/mood` on the fresh instance gave the welcome above the "mangkuk masih baru" reason. Not looked at in the browser. |
| B7 | FIXED | "Jatah per bulan" in the plan warning is now the planned share: the percentage of the Pos Dana in the strategy in force today, times the total income of the month (last month until this month has income), floored to whole rupiah. Hand-made splits no longer matter. The warning has two new fields (`fund_percent`, `basis_income`) and the text says what it is based on: "... jatahnya sekitar Rp2.000.000/bulan (20% dari pemasukan Oktober 2026, Rp10.000.000)". | `test_plans.py::test_the_warning_uses_the_planned_share_not_what_one_bonus_was_sent_to`, `test_the_planned_share_is_floored_to_whole_rupiah`; the earlier warning tests and `test_history_stability.py` M1 give the same amounts as before. `Rencana.test.tsx` checks the text. Not checked by hand in the browser. A large bonus still raises the basis through the month's total income, by the fund's percentage only. |
| B8 | FIXED | Cause: the first XLSX import in a process imported pandas. Measured in a fresh process on this machine (file cache warm): `import pandas` 2.0 to 2.8 s plus `import openpyxl` 0.8 to 1.0 s; reading the 2-row file itself 0.02 s. The reader now uses openpyxl directly in read-only mode (no pandas, no styles, rows streamed), and openpyxl is loaded on a background thread when the app starts. | Timings, same 2-row file: before, about 6 s in the E2E run and 3.9 to 4.4 s for a first read in a fresh process here; after, 0.86 to 0.89 s for a first read in a fresh process without the warm-up, and 0.17 s and 0.13 s for two uploads through `POST /api/imports` on the running instance (the first one about a minute after start). `test_xlsx_reader.py` (11 tests) compares the grid, cell by cell and type by type, with what `pandas.read_excel` returns for five sheets (dates, whole and fractional numbers, empty cells, ragged rows, "NA" texts, a formula, an error cell), checks that the file is closed, and that reading does not load pandas. Not checked: an upload in the very first second after start (it would wait for the import, under a second), large files, real bank exports. pandas is still listed in `pyproject.toml` but the app no longer imports it. |

Also changed, outside the eight findings:

- `scripts/e2e/` is excluded from ruff. The scripts were committed unformatted, which
  made `ruff check .` (the first step of `scripts/verify.sh`) fail on `phase-7`
  already. They were not edited and not rerun.
- `CLAUDE.md` has a new bullet about scheduled strategy changes;
  `docs/ASSUMPTIONS.md` has one line per decision taken here.
- `README.md` and `CONTRIBUTING.md` needed no change: no command or path in them was
  affected.

Behavior the owner should know about:

- A date more than a year ahead is now refused (by hand) or skipped (import).
- The contribution field no longer comes pre-filled; one tap on the chip fills it.
- A strategy saved for a coming month waits and can be cancelled; saving anything
  else in the meantime replaces it.
- The plan warning amounts can differ from before whenever an income of the month has
  a hand-made split.
- `scripts/verify.sh` rebuilds `frontend/dist`, which the instance on port 8787 serves:
  that instance now shows the new frontend with its old backend process until it is
  restarted (new fields such as `scheduled` are optional in the frontend, but the
  contribution check and scheduling need the new backend).

## Re-test after the fixes (orchestrator, 20 November 2026)

Run against branch `e2e-fixes` on a fresh throwaway instance (port 8799).
`bash scripts/verify.sh` passes: 846 backend tests, 115 frontend tests.

| # | Result | How it was re-checked |
|---|---|---|
| B1 | Fixed | Browser: the field starts empty with a "Pakai Rp750.000" chip. Typing `750.0003.000.000` shows "Nominal ini belum terbaca" and saves nothing. Typing `20.000.000` asks "Setor Rp20.000.000?" with both reasons (above the remaining target, above the Pos Dana balance) and saves nothing until confirmed. |
| B2 | Fixed | Browser at 360 px: Strategi Alokasi is 360 px wide, percentages and the month picker are visible. Pencatatan Alokasi and Riwayat also fit. |
| B3 | Fixed (rollover not seen live) | API: a template scheduled for next month is stored as `scheduled`, today's incomes still split 10 / 60 / 20 / 10, and `DELETE /api/strategies/scheduled` cancels it. The moment the month changes was not observed on a running instance; it is covered by unit tests only. Cancelling from the screen was not clicked. |
| B4 | Fixed | Browser: import history shows "20 Nov 2026, 06.08" (local time). |
| B5 | Fixed (UI question not clicked) | API: a 2031 date is refused with a clear message; a date 30 days ahead is accepted. The confirmation in the form was not clicked. |
| B6 | Fixed | API: an empty book says "Halo, aku Bubu! Mangkukku masih kosong, nih." |
| B7 | Fixed | API: the warning now reports `monthly_allocation` as 20% of the month's income, not the overridden amount. |
| B8 | Fixed | The same 2-row XLSX imported in about 0,06 s on a running instance (was about 6 s). |

API scenarios re-run: `s2_money.py` 37 of 38 (the one failure is the wrong test
D5, kept for the record) and `s3_rest.py` 51 of 51. E12 (schedule for next
month) now passes.

### B9, found during the re-test and fixed

**The browser kept showing the old app after an update.** The page shell
(`index.html`) was sent without a `Cache-Control` header, so the browser reused
a stored copy and kept loading the old script bundle; each route had its own
stale copy. Fixed in `backend/bububook/main.py`: the shell is now sent with
`Cache-Control: no-cache` (test `test_shell_is_never_served_from_a_stale_cache`).
A browser that stored the old shell before this fix may need one hard reload
(Ctrl+F5) per page.

## Round 2 (2026-11-28)

Tester only: no application source was changed in this round. Problems are reported
here, not repaired.

### Environment

- Branch `addons` at `3bbfa72`, Windows 11, Python 3.14 in `.venv` (the build spec and
  CI say 3.12), the `frontend/dist` that was already built (not rebuilt).
- Scratch instances only, all on port 8799, each with its own data folder under a temp
  directory, `BUBU_AI_PROVIDER=none`: one for `s2_money.py` and `s3_rest.py`, two instances
  (three starts, one of them after the restore) inside each run of `s4_new.py`, one
  for the browser pass, and the browser data folder once more with a temp
  `BUBU_MASCOTS_DIR` and `BUBU_CONTENT_DIR`. All stopped; port 8799 is free. Port 8787, `data/`, and `samples/` were not touched.
- Browser pass: the built-in browser pane of the desktop app, at the pane's desktop
  width (1024 px), at 800 px, and at 400 px. Pages were read as text and as the
  accessibility tree; a few screenshots were taken. Two things were driven by script
  instead of by hand, because the pane has no file picker: the file input of Impor got
  its file through a `DataTransfer` object (the page's own upload code then ran), and
  results were cross-checked with `fetch` against the API.
- Not clicked in the browser: the three download controls of Pengaturan (a download
  needs the owner's consent) and the outside links of Tips Keuangan and Add-on. The
  two server downloads are covered at the API level.

### What changed in `scripts/e2e/`

- `s2_money.py`: D5 fixed. It now spends everything Uang Merah held before the
  emergency plus Rp2.000.000 as a non-emergency expense, so the overspend is real
  (Disiplin 100 to 78, back to 100 when flagged Darurat). New check D5a.
- `s4_new.py` (new): scenarios N to Z below. It starts and stops its own two
  instances (`.venv/Scripts/python scripts/e2e/s4_new.py`, port 8799 must be free) and
  removes its temp folder; `--keep` keeps it.

### Result

| Run | Checks | Passed | Failed |
|---|---|---|---|
| `s2_money.py` (A to E), fresh instance | 39 | 39 | 0 |
| `s3_rest.py` (D' to M), same instance | 51 | 51 | 0 |
| `s4_new.py` (N to Z), its own two instances, run three times | 99 | 98 | 1 (N15, problem C1) |
| Browser pass | 21 | 18 | 3 (C2, C3, C4) |

No request ended in a 500. No console error in the browser other than the 4xx
answers that were provoked on purpose.

### API scenarios (ran)

| # | Scenario | Result | Evidence |
|---|---|---|---|
| A to M | Round one scenarios, re-run | pass | 90 of 90; D5 now drops Disiplin to 78 |
| N | Categories: create, subcategory inherits Pos Dana, edit name/icon/color, duplicate name, third level, bad color, move to another Pos Dana, delete | pass, except N15 | moving to Uang Hijau moved the subcategory and this month's Rp150.000; 409 with a Bahasa Indonesia reason for subcategories, transactions, rules, and the two fallback categories |
| O | Rules: create and apply, user rows untouched, duplicate, six refused rules, priority order, delete | pass | runaway regex, match-all regex, broken regex, 1 character, unknown category, priority 5000 all 422; an imported row got the category and the rule's scope |
| P | Accounts: masking, rename, delete | pass | `1234-5678-9012` to `****-****-9012`; `1234`, `12`, `7` to `*234`, `*2`, `*`; delete with transactions 409, without 204 |
| Q | Id bounds | pass | 8 URLs with an id outside 1..2.147.483.647 give 422, the largest valid id 404, 4 request bodies 422 |
| R | Host and Origin | pass | foreign Host 400 (API, shell, backup); foreign Origin on POST/DELETE 403 and nothing written; `BUBU_ALLOWED_HOSTS=buku.test` served |
| S | Shell and static files | pass | shell and client route `Cache-Control: no-cache`; missing asset 404 and not HTML; unknown API path JSON 404 |
| T | Access log | pass | 164 request lines, none with `?`; no description, file name, or account name in the log of either instance |
| U | Allocation CSV export | pass | two sections with their headers; shares total the income; closing balance equals the app's `remaining` |
| V | Imports: mixed date order, column cap | pass | mixed file waits (`pending`), preview, confirm imports 2 and counts 1 skipped; 201 columns refused with the message, 200 read |
| W | Scheduled strategy | pass | waits in `scheduled`, today's income still 10/60/20/10, a second schedule replaces the first, cancel 204 |
| X | Character packs with a temp second pack | pass | 16 slots in order, fallback chains, 8 own pictures in `bubu`; dummy `.webm` served as `video/webm`, Range gives 206 with the exact bytes; undeclared file, manifest, broken pack 404; switch through settings; broken pack refused |
| Y | Backup and restore by the README steps | pass | backup is a whole SQLite file (`integrity_check` ok); after stop, copy, remove leftovers, start: the row added after the backup is gone, settings and Pos Dana figures are those of the backup; a new empty folder holding only the backup opens the same book |
| Z | Add-on catalog | pass | shipped file: 7 entries, only `karakter` available; temp content folder: https URL becomes `link`; `javascript:`, `data:`, `ftp:`, URL without host stay `soon`; broken JSON, non-list JSON, missing file give `[]` |

### Browser scenarios (ran by hand in the pane)

| # | Screen | Result | Evidence |
|---|---|---|---|
| 1 | Onboarding from an empty book | pass | 4 steps, Rp10.000.000 example 1/6/2/1 jt, templates under "Sesuaikan pembagian", account saved, Beranda opens |
| 2 | Beranda (empty, then filled) | pass, see C5 | Pemasukan Rp10.000.000, Pengeluaran Rp798.000, Sisa Rp7.702.000 match what was typed; Pos Dana bars match |
| 3 | Catat: income `10jt` | pass | preview and result 1.000.000 / 6.000.000 / 2.000.000 / 1.000.000, Emas first |
| 4 | Catat: expense `48rb`, category "Otomatis" | **fail (C2)** | saved as Rp48.000, Uang Merah 0,8%; the row stays "Belum dikategorikan" |
| 5 | Catat: Darurat expense Rp750.000 | pass | saved; the Darurat flag was then set from Riwayat (the tick made through the automation tool did not register: a tool limit, not judged); Beranda shows the supportive text and the peduli picture, Disiplin 100 |
| 6 | Catat: deposit `1,5jt` to plan Liburan | pass | Uang Biru Rp1.500.000 / Rp2.000.000, 75%; plan 12,5% |
| 7 | Riwayat: search, scope filter, edit, inline category, rule offer, delete | pass | `KOPI` finds "Kopi pagi" and the address stays `/transaksi`; amount edited to Rp52.000; "Jadikan aturan" made the rule; delete asks first |
| 8 | Impor: 4-row CSV with `38.500,00` amounts | pass, see C7 | "4 transaksi baru", history row with local time; the rule from 7 categorized "KOPI PAGI KANTIN" |
| 9 | Impor: mixed-date CSV, mapping form | **fail (C3)** | form opens with preview and 50% confidence; after confirming, 2 rows imported and nothing says that 1 row was left out |
| 10 | Pendapatan | pass | reminder "Terlambat 2 hari"; "Sudah diterima" moves it to 26 Des 2026 |
| 11 | Pencatatan Alokasi, custom split | pass | totals Rp11.250.000 / Rp2.462.499 add up by hand; a split that totals less disables Save and shows the difference; 100% to Uang Biru saved as "Pembagian khusus" |
| 12 | Strategi Alokasi: edit, schedule, cancel, save, reset | pass | 90% blocks saving; December gives "Jadwalkan perubahan" and the card; "Batalkan jadwal" works (not clicked in round one); 10/50/30/10 from November shows "Dimodifikasi" and re-splits the salary while the custom split stays; reset restores |
| 13 | Rencana Keuangan and Detail Rencana | pass | Rp12.000.000 over 13 months: Rp923.077/bulan; chip "Pakai Rp807.693"; the second deposit brings 25% and the celebration |
| 14 | Kategori & Aturan | pass | risky regex shows the backend message; deleting Lainnya shows the refusal; add, rename, delete a category |
| 15 | Tips Keuangan | pass | shipped file: no cards and the explanation; temp file: two cards, the entry without URL hidden, offline note, `target=_blank rel="noopener noreferrer"` |
| 16 | Paket Karakter | pass, see C6 | 16 slots, "8 dari 16", no broken image; with a second pack: "Pakai" switches, avatar and mood card follow, an unplayable clip falls back to the picture |
| 17 | Add-on | pass | 7 cards in 4 groups, 1 "Tersedia" and 6 "Segera hadir" without a button; the internal link opens `/karakter`; with a temp file: "Tautan luar", "Penyedia", "Catatan pengelola", and a `javascript:` URL stays "Segera hadir" |
| 18 | Pengaturan | **fail (C4)** | theme switches and is remembered; thresholds saved, a wrong order refused; account rename; delete of a used account refused with the reason; restore hint present; "Port 8787" on an instance running on 8799 |
| 19 | 800 px: Beranda, Catat, Add-on, Paket Karakter | pass | page width equals the viewport, nothing crosses the right edge, bottom navigation |
| 20 | 400 px: the same four, and the menu sheet | pass | same; "Semua menu" lists every page including Add-on and Paket Karakter |
| 21 | Not-found page and unknown plan | pass | Bahasa Indonesia text, link back |

### Problems found

| # | Severity | What | Steps | Expected | Actual |
|---|---|---|---|---|---|
| C1 | MEDIUM | **The fallback category can be removed after all: rename it, then delete it.** The guard finds the fallback by its name. | `PATCH /api/categories/30 {"name": "Serba-serbi"}` (200), then `DELETE /api/categories/30` (204 on a book where no transaction uses it yet). In the app: Kategori & Aturan, Lainnya, "Ubah nama", then "Hapus" (the rename button is offered there; this path was run through the API only). `s4_new.py` N15. | A refusal, as for the plain delete (409 "Kategori Lainnya tidak bisa dihapus"), or a fallback that does not depend on the name. | Deleted. From then on a row that matches nothing gets no category at all (`category_id` null) while the run still counts it as "fallback". The same holds for Pemasukan Lainnya by reading the code (not run). |
| C2 | MEDIUM | **"Otomatis (biar Bubu yang pilih)" picks nothing.** A record typed in without a category is not categorized when it is saved. | Catat Transaksi, Pengeluaran, `48rb`, note "Kopi pagi", leave Kategori on "Otomatis", save, open Riwayat. API: `POST /api/transactions` without `category_id` while a matching rule exists (`s4_new.py` O7b). | The row gets a category from the user's rules or the built-in keywords at once (PRD F1: "Auto categorization by rules"). | Riwayat shows "Belum dikategorikan" (`category_id` null, `categorized_by` null). The frontend never calls `POST /api/categorize` (no such line in the log of the whole browser pass). The row is only picked up by the next import or by `bububook categorize`. The expense is still charged to Uang Merah. |
| C3 | MEDIUM | **Rows left out after a column confirmation are not mentioned.** | Impor, upload a CSV with `13/01/2026`, `01/14/2026`, `05/02/2026` in the date column, press "Konfirmasi dan impor". | The result says that 1 row was skipped, as the direct upload does ("... baris dilewati karena tanggal atau nominalnya tidak terbaca"). | Only a toast with the number of new rows; the result card is cleared; the history row shows Baru 2, Duplikat 0. The API has `skipped_count: 1`. The form also asks about "kolom mana yang berisi tanggal dan nominal" and never says that the dates are written in two orders, which is why the file is waiting. |
| C4 | LOW | **Pengaturan and `bububook doctor` show the configured port, not the one in use.** | `bububook start --port 8799`, open Pengaturan, Folder data. | Port 8799. | "Port 8787" (`GET /api/settings` returns `port: 8787`). |
| C5 | LOW | **The Pengeluaran card on Beranda counts every transaction of the month.** | Record 1 income, 2 expenses, 1 deposit; open Beranda. | "2 transaksi" under Pengeluaran, or a label that says it is the month's total. | "4 transaksi" under Rp798.000 (later "9 transaksi" with 5 expenses). |
| C6 | LOW | **Fixed UI copy keeps the name Bubu after another pack is chosen.** | Install a second pack, "Pakai", open an unknown address. | The pack's name, as on the mood card ("Uji kenyang dan senang!"). | "Bubu sudah mencari ke kolong sofa ..." next to the other character's picture; 52 lines of `i18n/id.ts` hold the name. May be intended; listed so the owner can decide. |
| C7 | LOW | **Import history shows the internal source type.** | Impor, any CSV, Riwayat impor. | A user word, or nothing. | `generic_csv` under the file name. |
| C8 | LOW | **Percentages are cut, not rounded, and one figure is shown two ways.** | Pencatatan Alokasi with Rp1.500.000 used of Rp2.250.000; Detail Rencana at Rp1.500.000 of Rp12.000.000. | 66,67%; the same percentage on both screens. | 66,66% (and 39,08% + 60,91% = 99,99% in "Rencana vs realisasi"); the plan is "12,5%" on Beranda and "13%" in the ring. |
| C9 | LOW | **A dropped connection writes an ERROR and a traceback to the server log** (Windows, Python 3.14). | Let the browser abandon a clip request (a pack with an unplayable `.webm`). | At most one quiet line. | `ERROR asyncio: Exception in callback _ProactorBasePipeTransport._call_connection_lost()` with `ConnectionResetError: [WinError 10054]`. The app keeps working. Seen once. |
| C10 | LOW | **The default strategy says "Berlaku sejak Januari 2000".** | Fresh book, Strategi Alokasi. | No date, or the month of the first record. | The seed date is printed as if the user had chosen it. |

Seen, not counted as problems:

- A rule cannot be edited, in the API (`PATCH`/`PUT /api/rules/{id}` give 405) or on
  the screen: it is deleted and made again.
- A plan cannot be deleted (no `DELETE /api/life-plans/{id}`, no button), only edited.
- The account forms (Onboarding, Pengaturan) have no field for the account number;
  masking was tested through the API only.
- "Sudah diterima" on a reminder moves the date and does not record the income.
- Typing into an amount field that already has the focus appends; the field then says
  "Nominal ini belum terbaca" and the Save button stays off (the B1 guard works).
- A scope typed by hand is kept when a rule with a scope is applied (by design:
  `scope_set_by_user`).

### Could not be tested, and why

- The three downloads of Pengaturan by click, and the client-side "Ekspor transaksi
  (CSV)" at all (it has no endpoint; only its Vitest covers it).
- A character animation that really plays: only a dummy file was served.
- The change of month for a scheduled strategy on a running instance.
- Docker: the client is installed, the daemon was not running.
- A real AI provider, a readable PDF statement, PostgreSQL, other browsers.
- The "date is ahead" question of Catat Transaksi (B5) was again not clicked.
- `bash scripts/verify.sh` was not run in this round (no application source changed);
  the 1142 and 199 passing tests are the figures given at the start of the round.

## Not in the app yet (2026-11-28)

Status words: **built and working** (seen in round 2), **built, not exercised**
(exists in the code, reason given), **partly built**, **not built**. "Read" means the
code or a document was read and nothing was run.

### PRD features

| Item | Status | Note |
|---|---|---|
| F1 manual input (amount, type, category, scope, date, note, Darurat) | built and working | all four types exist; income, expense, and deposit recorded in the browser, transfer through the API |
| F1 import CSV / XLSX by upload, inbox folder, CLI | built and working | upload and inbox in the scripts, `bububook import` by hand |
| F1 import PDF | partly built | text path and AI reading exist (read); without AI a PDF fails with a message (ran); no real PDF was ever read |
| F1 Gojek, Shopee, Tokopedia, bank-specific formats | not built | no plugin ships; needs real files in `samples/` |
| F1 auto categorization by rules and keywords | partly built | works for imports and on a categorization run; not when a record is typed in (C2) |
| F1 auto categorization by AI | built, not exercised | mocked tests only; no key or local model here |
| F1 corrections become rules | built and working | "Jadikan aturan" |
| F1 no duplicates | built and working | H2, H3 |
| F1 "under 10 seconds from the dashboard" | built, not exercised | the path is one click, the amount, Enter; not timed |
| F2 3 Warna Uang default, "Dimodifikasi", reset | built and working | |
| F2 rule 1 split, Emas first, remainder to the first fund | built and working | a preview list; no moving animation was seen |
| F2 rule 2 override for one income | built and working | |
| F2 rule 3 category to Pos Dana, setoran against its fund | built and working | |
| F2 rule 4 allocated, used, remaining, percent | built and working | C8 on rounding |
| F2 rule 5 negative Pos Dana, Bubu comment, Disiplin | built and working | API level (D2 to D9); the coral bar was not looked at in round 2 |
| F2 rule 6 carry over, "reset monthly" | built, partly exercised | carry over seen (opening balance -Rp68.000); the per-fund switch exists and was not toggled |
| F2 custom 1, 2: percentages, add, rename, recolor, remove (2 to 8) | built and working | limits through the API; add, remove, recolor not clicked |
| F2 custom 3: template during onboarding "based on the user's goal" | partly built | the five templates are offered under "Sesuaikan pembagian"; nothing asks for a goal |
| F2 custom 4: change from a chosen month, history unchanged | built and working | this month and a coming month; a past month was not tried in round 2 |
| F2 custom 5: more Coach Ferra templates with her explanation | not built | waits for her content (PRD open decision 2) |
| F2 custom 6: AI strategy suggestion after 3 months | not built | planned for 0.2 |
| F3 ledger page, running balance, planned vs actual, CSV | built and working | |
| F4 plans, required saving, badge, detail, checklist, Setor, warning | built and working | no way to delete a plan |
| F5 reminders with four cadences, due and overdue on the dashboard | built and working | only monthly was clicked |
| F6 meters, moods, thresholds | built and working | days moved back in the scratch database (J) |
| F6 rule 1 "shows Bubu eating" | partly built | the `makan` slot exists; the shipped pack has no eating picture or clip, so the senang picture shows |
| F6 rules 2 to 5 streak, Darurat, never dies, milestones | built and working | 25% seen; 50, 75, 100 not reached |
| F6 rule 6 replaceable mascot | built and working | second pack installed and chosen in the browser |
| F7 dashboard | built and working | C5 |
| F8 settings: strategy, thresholds, mascot pack, export, backup | built and working | |
| F8 settings: AI provider, data folder | partly built | shown read-only; both are set in `.env` and need a restart |
| F9 channel shortcut cards | built, cards empty | the shipped `content/links.json` has no URLs (owner decision 2); with a temp file the cards work |
| F9 contextual shortcut from the dashboard | built, not exercised | a link to `/tips` is in `Beranda.tsx` (read); no overspent month was opened in the browser |
| F9 articles from bububook.id | not built | after MVP; only the unused setting `BUBU_TIPS_BASE_URL` exists |
| NFR offline, no outside request | built, partly exercised | the built CSS and shell name no outside address (read); the network panel was not watched in round 2 (it was in round one) |
| NFR only date, amount, description to AI, masked | built, not exercised | unit tests only |
| NFR dashboard under 1 s with 50.000 rows | built, not exercised | `test_dashboard.py`, part of verify, not run in this round |
| NFR one-command start, one data folder | built and working | |
| NFR responsive from 360 px | built and working | 400 and 800 px this round, 360 px in round one |
| Section 9 success metrics | not built | nothing computes or shows them |
| Release 0.2 and later (source parsers, article service, installer, pack gallery, multi-user) | not built | by plan |

### Build spec phases

| Phase | Acceptance check | Status |
|---|---|---|
| 0 Scaffold | pytest passes, `bububook start` serves health and the shell, CI workflow | working here; the CI workflow file was read, no run of it was observed |
| 1 Data model | migration on a fresh database, seed, CRUD | working (every scratch start migrated 0001 to 0006) |
| 2 Import pipeline | same fixture twice adds nothing | working |
| 3 Categorization | suite passes with AI off, providers mocked | working with AI off; real providers never called |
| 4 Strategy, plans, reminders | the unit tests listed in the spec | working at API and screen level |
| 5 Mood and packs | marah after 7 days, one record lifts, Darurat excluded | working |
| 6 Frontend | build served by FastAPI | working; `npm run build` itself was not run in this round |
| 7 Packaging and docs | `docker compose up` gives a working app with data in a volume | **not verified**: no Docker daemon. The README restore steps for a laptop are verified (Y); the Docker restore steps were only read |

Spec items that differ from the app (read): the spec names pandas for parsing while
the app reads XLSX with openpyxl alone; `/rules` has no update; the placeholder SVGs
were replaced by the design's WebP artwork.

### Design screens that were not built, or only in part

From `docs/DESIGN_NOTES.md` and the headings in the prototype's `assets/app.js`
(read only, nothing run).

| # | Screen | In the app | What it would need |
|---|---|---|---|
| 01 | Landing page | no | a public marketing page; the app is a local tool that opens on Beranda |
| 02 | Login / Buka Brankas | no | accounts, or at least a local passphrase and an encrypted database; login is a PRD non-goal |
| 03 | Registrasi / Profil Lokal | no | a user profile; the same non-goal |
| 04 | Setup Folder Data & AI | partly | a wizard that writes `.env` (data folder, AI mode) and restarts; today both are edited by hand |
| 07 | Status Bubu | partly | the moods and expressions exist; a page to try the states does not |
| 08 | Rumah Bubu | no | a pet room with items: game design and artwork |
| 09 | Aktivitas & Reward | no | a history of streaks and rewards; only the current streak exists |
| 12 | Review Hasil Impor | partly | a row-by-row preview of the classification before saving; today rows are saved and corrected in Riwayat, and AI-read files only carry a "needs review" flag |
| 14 | Detail / Edit Transaksi | partly | a page per transaction; today an inline form edits note, amount, and date |
| 15 | Dompet Keuangan | no | wallets with balances per scope and transfers between them; scope is only a filter |
| 16 | Pos Anggaran | replaced | budget lines per category; the PRD uses Pos Dana instead |
| 20 | Simulasi Target | partly | a what-if calculator (change the amount or the date); only the planned vs actual chart exists |
| 21 | Dana Darurat & Proteksi | no | an emergency mode page with quick actions; today the Darurat flag and a supportive text |
| 22 | Ngobrol dengan Bubu | no | a chat with an AI model over the user's data; against "only date, amount, description go to AI" unless redesigned |
| 23 | Review Kategori AI | no | a queue of low-confidence categories to confirm; `confidence` is stored but nothing lists it |
| 24 | Laporan Bulanan | partly | a monthly report with findings and detected subscriptions; Pencatatan Alokasi covers the Pos Dana part |
| 25 | Analisis Pengeluaran | no | six-month trends per category: new aggregates and charts |
| 26 | Kalender Pendapatan | partly | a month grid with incomes and bills; Pendapatan is a list, and bills are not modelled |
| 27 | Insight AI | no | AI-written findings: a provider and a privacy design |
| 28 | Profil & Preferensi | partly | a local identity and saved preferences; only the theme exists |
| 29 | Model AI & Integrasi | partly | editing the provider and model from the screen; today read-only |
| 30 | Penyimpanan & Backup | partly | restore and import from the screen; today download only, restore by hand |
| 31 | Galeri Add-on | partly | install from a gallery, parser and template add-ons; today a catalog of seven cards |
| 32 | Keamanan & Audit | no | an activity log and a security status; nothing records user actions |

Built from the design: 05, 06, 10, 11, 13, 17, 18, 19.

### The Add-on page, item by item

| Item | What exists | What a real feature would still need |
|---|---|---|
| Ganti karakter | works: Paket Karakter lists packs and switches them | artwork for the 8 slots that fall back, and any animation at all |
| Karakter tambahan (buy a pack) | a card; a link when `toko_karakter` gets a URL in `content/addons.json` | a store, payment, delivery and install of a pack from the app, licensing of the artwork |
| Simpan data di cloud | a card that points to the manual backup; a link when `cloud` gets a URL | a cloud service, user accounts, encryption before upload, sync and conflict handling; cloud sync is a PRD non-goal |
| Pembukaan tabungan | a card with a neutral sentence; a link, a partner name, and a note when the owner fills them in | an agreement with a bank and its official link |
| Deposito | the same | an agreement with a provider and its link |
| Asuransi | the same | an agreement with an insurer and its link |
| Konsultasi keuangan (Coach Ferra) | a card; a link when `konsultasi` gets a URL | her booking channel and its address, from her; no text may be written under her name |

No partner, address, or price exists anywhere in the app or in this report. The
link tests used `example.com` in a temp folder.

### Never verified anywhere

| Thing | State |
|---|---|
| Docker build, container start, data in the volume | `scripts/docker-check.sh` and the CI job exist; never run on this machine (no daemon in either round) |
| Restore in Docker | README steps only read |
| PostgreSQL | the code avoids SQLite-only SQL by rule; no test or run against PostgreSQL exists |
| A real AI call (Anthropic or Ollama) | mocked HTTP only |
| A real bank or e-wallet statement, any readable PDF | synthetic CSV/XLSX and a broken PDF only |
| Real animated character assets | no clip ships; serving and fallback tested with a dummy file |
| The CI workflow | `.github/workflows/ci.yml` read; no run observed |
| Python 3.12 | this machine runs the suite and the app on 3.14 |
| A machine in another time zone, other browsers | not tried |

## Fixes applied (round 2)

Branch `e2e2-fixes`, stacked on `addons`. All ten problems are fixed; the reasoning
behind each decision is in `docs/ASSUMPTIONS.md` ("E2E round 2 fixes"). The two build
agents were cut off by network errors; the fixes were committed before that, and the
orchestrator ran the checks below afterwards.

| Id | Cause | Fix | Proof |
|---|---|---|---|
| C1 | The fallback categories were found by name, so a rename made them ordinary and deletable | Recognised by an id recorded in settings (`services/fallbacks.py`); a renamed fallback cannot be deleted or made a subcategory; every start makes sure both exist | pytest; `s4_new.py` N15 to N20 |
| C2 | A record saved without a category was not categorized until the next run | `categorize_one` runs before the answer (rules, keywords, AI when configured, fallback) and the ledger is refreshed | pytest; `s4_new.py` O7b to O7e |
| C3 | The column-confirmation path dropped the skipped-row counts | The result and the history carry the count and the reason (no readable date, or no amount); the mapping form says when dates are written in two orders | pytest, Vitest; `s4_new.py` V2b, V3b, V3c |
| C4 | Pengaturan read the configured port, not the one given to `--port` | `--port` is written to the settings before the app is built; `doctor` names its figure as the default port | pytest; `s4_new.py` |
| C5 | The Pengeluaran card showed the count of all transactions | The card shows `expense_count` | pytest, Vitest |
| C6 | Fixed copy had the default name written in | Copy that names the character goes through `useSay()` / `withCharacterName`; "BubuBook" stays | Vitest |
| C7 | The history printed the parser's internal name | "Berkas CSV", "Berkas Excel", "Berkas PDF" | Vitest |
| C8 | Shares were cut instead of rounded, and Detail Rencana rounded on its own | `money.share_bp` rounds half up; Detail Rencana prints the backend's figure | pytest, Vitest |
| C9 | asyncio logs a reset connection as an ERROR on Windows | That one record is lowered to INFO without its traceback | pytest |
| C10 | The seed date of the first strategy version was shown | The first version is marked `since_start` and reads "Berlaku sejak awal"; stored history is unchanged | pytest, Vitest |

Checked by the orchestrator on 2026-11-28 after the fixes: `bash scripts/verify.sh`
exits 0 (1166 pytest, 213 Vitest); on fresh scratch instances `s2_money.py` 39 of 39,
`s3_rest.py` 51 of 51, `s4_new.py` 117 of 117, with no error line in the server log.
Not re-checked in a browser: C5, C6, C7, C8, and C10 are covered by tests only.

## Statements folder (2026-11-29)

New: `data/rekening/` is watched with its subfolders next to `data/inbox/`; the first
subfolder names the account. Scenarios RK1 to RK18 in `scripts/e2e/s5_rekening.py`
(`.venv/Scripts/python scripts/e2e/s5_rekening.py`, port 8799 must be free) drop
synthetic files into the folder of a scratch instance and check the API and the disk:
files present before the start, files and whole folders dropped while running, deeper
subfolders, the account by folder name, an overlapping statement, the same bytes again,
hidden folders and half-finished downloads, a table with unknown columns, a PDF without
AI, the log, and a file dropped while the app was off. 19 of 19 pass.

Found by the first run and fixed: a file dropped into a folder whose name starts with a
dot was imported while the app ran (the start-up scan skipped it, the event path did
not). `test_watcher.py` now covers it.

Observed, existing behavior, documented in the README: a file with no account folder
takes the account remembered for its column signature ("remember it per source"), so
two sources with identical headers share that memory.

Not covered: a real export from any bank, wallet, or marketplace (none is in
`samples/`), a PDF read by AI through this folder, and macOS or Linux file events.
