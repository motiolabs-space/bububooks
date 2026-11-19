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
