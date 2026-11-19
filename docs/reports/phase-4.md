# Phase 4 report: allocation strategy, life plans, reminders

Branch `phase-4`. Backend only; the screens are Phase 6.

## Plan that was followed

1. Money math in one small module (integer rupiah, basis points, no floats).
2. Strategy versions: which version covers a date, saving a new version, reset.
3. A ledger service that keeps `income_allocations` and the fund of each expense right,
   at creation, at import, on every edit, and for rows that already existed.
4. Fund month view with carry over, allocation ledger, CSV export.
5. Life plans, contributions, income reminders.
6. Dashboard aggregation in SQL, settings, Tips Keuangan links.
7. Tests next to each part, a migration for the new index, docs.

## What was built

**Money (`services/money.py`)**
- `split_amount`: each share floored, remainder to the first fund (Emas in the default).
  `ceil_div` for the required saving. API money fields are strict integers, so `60.0`
  or `"1000"` is refused before it reaches any calculation.

**Strategy (`services/strategies.py`, `services/strategy_changes.py`, `api/strategies.py`)**
- `GET /api/strategies`, `GET /api/strategies/active`, `GET /api/strategy-templates`,
  `POST /api/strategies` (new version), `POST /api/strategies/reset`.
- Saving is refused unless there are 2 to 8 Pos Dana that total exactly 10000 basis
  points, with unique keys and names. A save never edits a row: it adds a version with
  `effective_from` (first day of a month, default the current month, not in the future,
  not before the previous version). `is_modified` marks a changed template.
- Category to fund mapping on a strategy change (phase 1 review M4): every fund key that
  disappears is mapped to a fund of the new version (request map, then the fund with the
  closest purpose, then the fund with the largest share). Categories and plans are
  rewritten, the map is stored, and the old balance carries over to the mapped fund.
  Phase 1 review M3 is fixed too: subcategories follow their parent's fund.

**Ledger (`services/ledger.py`)**
- Every `pemasukan` has one `income_allocations` row per fund of the version that covers
  its date. Every `pengeluaran` and `setoran` has `fund_id` stamped, which is what keeps
  earlier months unchanged when the strategy changes.
- Covered paths: `POST /api/transactions`, `PATCH` (amount, date, type, category,
  description, fund), `DELETE`, imports, categorization runs (API, CLI, new rule), and a
  sync at every app start that fills whatever is missing (rows from phases 2 and 3).
- Override: `PUT /api/transactions/{id}/allocation` must total the income exactly;
  `DELETE` returns to the automatic split; `GET` reads the split. An override can also be
  sent when the income is recorded.

**Funds and ledger (`services/funds.py`)**
- `GET /api/funds/summary?month=`: carry in, allocated, used, emergency part, remaining,
  percent used, planned against actual percent. Carry over honors `carry_over` (reset
  monthly) and follows funds across strategy versions. Balances may be negative.
- `GET /api/allocations?month=`: each income with its split, each fund with opening and
  closing balance. `GET /api/allocations/export`: the same as CSV (formula-safe).

**Plans and reminders (`services/plans.py`, `services/reminders.py`, `api/plans.py`)**
- `GET/POST /api/life-plans`, `GET/PATCH /api/life-plans/{id}`,
  `POST /api/life-plans/{id}/contributions` (a `setoran` from the plan's fund).
- Required monthly saving: whole rupiah, rounded up; all of it due when no month is
  left; Rp0 when the target is reached. Badge `sesuai_rencana`, `tertinggal`, `tercapai`.
  Plan detail has planned against actual per month and the contribution checklist.
  Warning list when the plans of a fund need more than the fund receives.
- `GET/POST/PATCH/DELETE /api/income-reminders`, `POST .../{id}/received`.

**Dashboard, settings, tips (`services/dashboard.py`, `api/dashboard.py`)**
- `GET /api/dashboard?month=`: month totals, fund figures, plans, due and overdue
  reminders. All sums are done by the database over date ranges. `mood` is a null
  placeholder for Phase 5.
- Migration `0004` adds the index `ix_transactions_type_date`.
- `GET/PUT /api/settings`: mood thresholds and mascot pack; start configuration read-only.
- `GET /api/tips/links`: reads `content/links.json`, hides entries without an `https://`
  URL, contacts nobody. `content/links.json` was not changed (all URLs still empty).

## Acceptance checks

VERIFY_TABLE

## Verify output

VERIFY_SUMMARY

## Skipped or uncertain

- Scheduling a strategy change for a month that has not started is refused. The PRD says
  "from a chosen month"; choosing the current month or (on a fresh install) the very
  start is supported. Reason: categories are rewritten at save time, and a future start
  would leave the weeks in between pointing at funds that do not exist yet.
- Going from a generic template back to 3 Warna Uang cannot tell safety from giving any
  more: what was under Dana Lain returns as Uang Hijau. The user can remap categories.
- An income edit that breaks a hand-made split falls back to the automatic split without
  a warning in the response. The frontend should re-read the allocation after an edit.
- The type decides how a row counts: an expense with a transfer category (cash
  withdrawal, e-wallet top up) still draws from the fallback fund until the user changes
  its type to `transfer`. Phase 3 left this decision to this phase.
- Kickoff row 9 also mentions a CSV export of transactions and a backup download. The
  phase task lists only the allocation ledger export, so those two are not built.
- `POST /api/checkins`, `GET /api/mood`, `GET /api/mascots` belong to Phase 5.
- A record made by hand is not matched against a later statement import (random hash).
- PostgreSQL was not run (none on this machine). The new queries use portable SQLAlchemy
  only: sums with `CASE`, `EXISTS`, date ranges, `UPDATE ... WHERE`; no `strftime`.
- Open findings of earlier reviews were left alone except phase 1 M3 and M4 (above).
- The plan badge uses the plan's `created_at` as the start of the planned line; a plan
  created with money already saved is simply ahead of that line.
