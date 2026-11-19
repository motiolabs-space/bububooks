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

Phase 4 check from the build spec: unit tests for each item below.

| Check | Result | Where |
|---|---|---|
| Income split and rounding | PASS | `test_money.py` (floor, remainder to first, totals for many amounts), `test_allocations.py::test_an_income_is_split_when_it_is_recorded`, `::test_the_rounding_remainder_goes_to_emas` |
| Override (must total the income) | PASS | `test_allocations.py::test_a_single_income_can_get_its_own_split`, `::test_an_override_must_total_the_income_exactly` (8 bad cases), `::test_an_override_can_be_given_when_recording` |
| The 100% validation | PASS | `test_strategies.py::test_a_strategy_that_does_not_total_100_percent_is_refused`, `::test_the_number_of_funds_must_be_2_to_8`, `::test_validation_also_holds_below_the_api` |
| Seeded 3 Warna Uang default | PASS | `test_strategies.py::test_the_seeded_default_is_3_warna_uang`, `::test_templates_come_from_the_prd` |
| Reset to original | PASS | `test_strategies.py::test_reset_restores_the_original_template`, `::test_reset_of_a_custom_strategy_goes_to_3_warna_uang` |
| Tips links endpoint, empty URLs hidden | PASS | `test_dashboard.py::test_tips_links_hide_entries_without_a_url`, `::test_the_shipped_links_file_has_no_url_so_every_card_is_hidden`, `::test_tips_links_survive_a_broken_file` |
| Strategy versioning: earlier months unchanged | PASS | `test_strategies.py::test_changing_the_strategy_leaves_earlier_months_unchanged` (splits, fund figures, and ledger of January and February compared before and after a March change) |
| Fund month summary with carry over | PASS | `test_funds.py::test_unused_balance_carries_over_to_the_next_month`, `::test_a_fund_that_resets_monthly_does_not_carry_over`, `::test_a_fund_may_go_negative_and_the_debt_carries_over`, `::test_balances_follow_the_funds_across_a_template_switch` |
| Required-saving math | PASS | `test_plans.py::test_required_monthly_saving` (15 cases: rounding up, no months left, date passed, target reached or exceeded), `::test_months_between_rounds_up` |

Extra points from the phase notes:

| Point | Result | Where |
|---|---|---|
| Expenses still land in a fund after a template switch | PASS | `test_strategies.py::test_switching_template_moves_every_expense_category_to_a_fund_that_exists`, `::test_every_seeded_expense_category_maps_into_every_template` |
| Imported and existing incomes get allocations | PASS | `test_allocations.py::test_imported_incomes_are_allocated_and_expenses_get_a_fund`, `::test_rows_from_before_this_phase_are_backfilled_at_start` |
| Edit, delete, amount, date, type keep allocations consistent | PASS | `test_allocations.py` section "edits keep the ledger consistent" (5 tests) |
| Endpoints of kickoff row 9 | PASS | `POST /transactions`, `DELETE /transactions/{id}`, `POST /life-plans/{id}/contributions`, `GET /settings`, `GET /allocations/export`, all tested |
| Dashboard under 1 second with 50.000 transactions | PASS | `test_dashboard.py::test_dashboard_stays_fast_with_50000_transactions`: best of three under 1.0 s; measured 0.04 to 0.08 s on this machine, and the sums are checked against the seeded rows |
| No URL or handle added to `content/links.json` | PASS | file unchanged; a test asserts every URL is empty |

## Verify output

`bash scripts/verify.sh`: exit 0, `VERIFY OK: all checks passed`.

| Step | Result |
|---|---|
| backend: ruff check | PASS |
| backend: ruff format --check | PASS |
| backend: mypy (strict, 97 source files) | PASS |
| backend: pytest | PASS, 702 passed in about 107 s (450 before this phase) |
| frontend: eslint | PASS |
| frontend: prettier --check | PASS |
| frontend: typecheck | PASS |
| frontend: vitest | PASS, 3 passed |
| frontend: build | PASS |

The script itself changed in one place: `BUBU_CONTENT_DIR` is unset with the other
variables. It needs no network and no Docker; the test suite still refuses every
connection that leaves this machine.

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
