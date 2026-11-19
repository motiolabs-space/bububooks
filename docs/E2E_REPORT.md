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
