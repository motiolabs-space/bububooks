# Review: Phase 4 (Allocation strategy, life plans, reminders)

Branch `phase-4`, commits `phase-3-done..273f283`. Reviewed against `docs/PRD.md`
(F2 rules 1 to 6 and customization 1 to 4, F3, F4, F5, F9, section 8) and
`docs/BUBUBOOK_BUILD.md` (section 10 Phase 4). No source code was changed. No network
was called. Every probe ran through the project `.venv` against the real API
(`TestClient`) on scratch databases in a temp folder; `data/` was never touched.

## Acceptance checks (run by the reviewer)

| Check | Result | Evidence |
|---|---|---|
| `bash scripts/verify.sh` | PASS | Exit 0, `VERIFY OK`: ruff, format, mypy PASS; pytest 702 passed (224 s, with probes running beside it); eslint, prettier, typecheck, vitest (3), build PASS. |
| Income split and rounding | PASS | `split_amount` and the API probed with Rp1, Rp3, Rp9.999.999, Rp10^13 across 3, 4, and 8 funds: shares floored, remainder to the first fund, shares always total the income (for example Rp9.999.999 over 8 funds: 1.250.006 + 7 x 1.249.999). `60.0`, `"1000"`, `1.5`, `0`, `-5`, `true`, and 10^13+1 are refused (422). |
| Override must total the income | PASS | 999 and 1001 of 1000 refused, duplicate fund and unknown fund refused, float refused, exact total accepted; an amount edit that breaks the total falls back to the automatic split (logged assumption). |
| 100% validation, 2 to 8 funds | PASS | 9999 bp and 10001 bp refused; 1 fund and 9 funds refused; float and negative percent refused; 8 funds accepted. |
| Seeded 3 Warna Uang default, reset | PASS | Tests read and run; reset goes to the template of the current strategy (logged assumption). |
| Tips links endpoint, empty URLs hidden | PASS | `content/links.json` unchanged since Phase 3, all URLs empty, only the name and platform as text; endpoint reads a local file only. |
| Strategy versioning: earlier months unchanged by a change | PASS for the change itself; FAIL afterwards (H1, H2) | Probe: custom strategy, January and February data, change in March: fund summary and ledger of January and February byte-identical before and after. An income edited later uses the version of its date (January income re-split with the January funds; re-dating moves it between versions). But a later edit of an old expense, and a return to earlier fund keys, do change or misreport funds (H1, H2). |
| Fund month summary with carry over | PASS for one key history; FAIL across a template round trip (H2) | Carry over, negative carry, reset monthly, switching back to carry over, and a template switch all probed and correct. |
| Required-saving math | PASS | Integer, rounded up; target date today or past gives everything missing; reached or exceeded gives Rp0; Rp10^13 fine. |
| Setoran and contributions | PASS | A contribution is a negative `setoran` stamped with the plan's fund; `saved_amount` moved exactly once on create, amount edit, re-date, retype, delete; wrong fund for a plan refused. |
| Warning when plans exceed the fund's allocation | PASS in a stable strategy; wrong after a key change (M1) | Probe: Rp2.500.000 needed against Rp2.000.000 Biru gives the warning. |
| Edit, retype, re-date, delete keep allocations consistent | PASS for incomes; FAIL for old expenses (H1) | Retype expense to income to transfer and back, delete: allocations and `fund_id` follow each time. |
| Data leaving the machine, raw statement content in logs | PASS | Two new log lines, neither carries row content; no network client in the new modules. |
| Invented formats, URLs, Coach Ferra content | PASS | No URL, handle, or text attributed to her was added. |
| PostgreSQL portability | PASS by reading (not run, none on this machine) | No `strftime` or SQLite-only function; amounts and sums are `BigInteger` and converted with `int()`; booleans compared with `.is_()`; every GROUP BY selects only grouped columns and aggregates; Rp3x10^13 month total probed. |

## CRITICAL

None.

## HIGH

### H1. Editing or back-dating an expense after the fund keys changed moves it to the wrong Pos Dana (history changes)

Files: `backend/bububook/services/ledger.py:125-134` (`refresh_transaction`) and `:286-288`
(`_stamp_expenses`), `backend/bububook/services/strategies.py:60-78` (`resolve_fund`).

The fund of an expense is always recomputed from the category's *current* `fund_key`, and
the key map is only stored old to new. For a date in an earlier version the current key
does not exist there, so it falls to an alias or to the largest fund.

Probe 1 (custom keys): strategy `a` 70 / `b` 30, category Makanan mapped to `b`, January
expense Rp400.000. March: new strategy `c` / `d` with map `a->c`, `b->d`. Then
`PATCH /api/transactions/{id} {"amount": 400001}` on the January expense:
January before `a used 0, b used 400.000`; after `a used 400.001, b used 0`.

Probe 2 (built-in templates only): 3 Warna Uang, January Zakat expense Rp50.000 in Emas.
March: switch to Sederhana. Editing that expense by Rp1 moves it from Emas to Hijau in
January. A new Zakat expense dated February also lands in Hijau.

The same path is taken by an import of an older statement, by `POST /api/categorize`, and
by a new rule applied to existing rows, so importing last quarter's statement after a
template switch files it in the wrong funds. This contradicts PRD F2 customization 4
("history never changes") and rule 3.

Suggested fix: (a) in `refresh_transaction`, keep the existing `fund_id` of a `pengeluaran`
when neither its category nor the strategy version of its date changed; (b) when the date
lies in an earlier version, translate the category's current key backwards through the
key maps of the later versions (invert `strategy.keymap.<id>`; when several old keys map
to one new key, prefer the key the category had, which needs the category's old key stored
in the map, for example `strategy.catmap.<id>` = category id to old key) before falling
back; (c) add tests: edit amount of a pre-change expense, back-dated record, and import
after a change, for both a custom and a built-in switch.

### H2. After returning to earlier fund keys in a later month, a fund shows Rp0 allocated forever (Uang Emas after Sederhana and back)

Files: `backend/bububook/services/strategies.py:120-131` (`Timeline.carry_target`),
`backend/bububook/services/funds.py:143-151` (`fund_summary`) and `:110-130` (`_carry_in`).

`carry_target` walks a key from its first appearance through every version, whatever the
date of the money. Once a key was dropped and comes back, everything under that key,
including money recorded in the current version, is sent along the old detour.

Probe: January 3 Warna Uang, income Rp1.000.000. March: Sederhana. May: template
`tiga_warna_uang` again, income Rp1.000.000 on 5 May. `GET /api/transactions/{id}/allocation`
shows Emas Rp100.000, Hijau Rp100.000 (correct), but `GET /api/funds/summary?month=2026-05`,
`GET /api/allocations`, and the dashboard show `emas: allocated 0, remaining 0` and
`hijau: allocated 200.000`. June and every later month stay that way. The ledger page
therefore contradicts itself (split says Emas got money, balance says it did not), and the
default method's giving fund is dead after a round trip. Contradicts F2 rules 1 and 4, F3.

Suggested fix: never remap amounts dated inside the target version (in `fund_summary` use
the key as stored for in-month rows). For carry in, aggregate the net per version interval
and map each interval's keys forward starting from the version that recorded them
(`carry_target(source_index, target_index, key)`), instead of from the first version that
ever had the key. Add a test with the round trip across three different months (the
existing `test_back_to_3_warna_uang_from_a_generic_template` does it within one month, where
the middle version is not in force).

## MEDIUM

### M1. Plan warning compares against the wrong keys after a strategy change

File: `backend/bububook/services/plans.py:187-206` (`fund_warnings`).
Plans carry the new fund key, but when this month has no income yet the comparison uses
last month's allocations under the old keys. Probe: December after a switch to Sederhana,
no December income: warnings `simpanan needs 3.332.667, monthly_allocation 0` and
`lain needs 999, monthly_allocation 0`, although Biru received Rp2.000.000 and Hijau
Rp1.000.000 in November (the `lain` warning is false).
Fix: map the received keys to the active version with the timeline (the corrected
`carry_target`) before comparing; add a test.

### M2. Two key-changing saves in one month send older balances to the largest fund

File: `backend/bububook/services/strategy_changes.py:188-190`.
The second save of a month replaces the first, so its key map must also cover the keys of
the versions before, but those are resolved without the earlier map. Probe: 3 Warna Uang
with Rp1.000.000 in January; March save `c`/`d` (all mapped), then March save `e` 90 / `f` 10
with `category_fund_map {"c": "f", "d": "f"}`: the whole Rp1.000.000 carries into `e`,
not `f`.
Fix: for a dropped key not named in the request, first follow the stored maps of earlier
versions (`emas -> d -> f`) and only then use aliases and the fallback.

### M3. Tests miss the cases that fail

Files: `backend/tests/test_strategies.py`, `backend/tests/test_funds.py`,
`backend/tests/test_allocations.py`, `backend/tests/test_plans.py`.
No test edits, back-dates, imports, or recategorizes an expense dated before a strategy
change (H1); no test returns to earlier keys in a later month (H2); none checks reset
monthly followed by carry over across versions, a negative balance in a reset-monthly
fund, or the plan warning after a strategy change (M1). The "earlier months unchanged"
test compares only immediately after the change.
Fix: add these as regression tests with the fixes above.

### M4. A fund sent without `key` is treated as a new fund

File: `backend/bububook/services/strategy_changes.py:51-62` (`_from_inputs`).
`{"name": "Uang Merah", "percent": 5000}` without `key` gets the key `uang_merah`; the real
`merah` counts as removed, and its categories, plans, and balance move by alias or to the
largest fund. One forgotten field in a client silently reshuffles the user's funds.
Fix: when `key` is missing, reuse the key of the fund with the same name (case-insensitive)
in the current strategy; slug only for a name that is new.

## LOW

### L1. A plan contribution that is retyped loses its plan for good

File: `backend/bububook/services/transactions.py:277-280`.
Changing a plan `setoran` to another type refunds the plan and clears `life_plan_id`;
changing it back needs a `fund_key` and cannot name the plan. Logged in part
(ASSUMPTIONS "delete it and record it again"). Fix: accept `life_plan_id` in
`TransactionUpdate` when the new type is `setoran`.

### L2. `saved_amount` clamp hides drift

File: `backend/bububook/services/transactions.py:164`.
`max(saved + delta, 0)` silently absorbs a mismatch after a manual `saved_amount` edit, and
`plan_months` then shows a negative opening figure (`plans.py:227`). Fix: keep manual
adjustments as a separate figure, or document the clamp in the API answer.

### L3. CSV export holds only the income splits

File: `backend/bububook/services/funds.py:255-289`.
PRD F3 lists the running balance per Pos Dana on the ledger page; the export has no
opening, used, or closing balance. Fix: add a second section or a `?view=funds` export.

### L4. Timing-based performance test can flake

File: `backend/tests/test_dashboard.py:124`.
Best of three under 1.0 s is a wall-clock assertion; the suite took 224 s instead of 107 s
while probes ran beside it. Fix: keep it, but mark it so a loaded CI machine can skip or
relax it, and also assert the query count.

### L5. Plan badge mixes UTC and local dates

File: `backend/bububook/services/plans.py:150-156`.
`plan.created_at.date()` is a UTC date and `today` is local; in WIB a plan made before
07:00 starts "yesterday". Fix: convert `created_at` to local time before taking the date.

### L6. PostgreSQL was read, not run

The new SQL looks portable (see the table above), but nothing in the suite executes it on
PostgreSQL. Fix: an optional test run against `DATABASE_URL` when one is provided.

VERDICT: FIX

## Fixes applied

Regression tests are in `backend/tests/test_history_stability.py` (16 tests; 13 of them
fail on the reviewed code). `bash scripts/verify.sh`: VERIFY OK, pytest 718 passed.

| Finding | Status | What was done |
|---|---|---|
| H1 | FIXED | Root cause: a fund was worked out from the category's key of today against a version that never had that key. Now each version keeps the category keys it had (`strategy.catmap.<id>`, written when the version is replaced), and `Timeline.expense_fund` / `category_key` / `translate` resolve a fund against the version of the date, walking the key maps backwards when no record exists. Used by `refresh_transaction`, `sync_ledger` (import, categorize, rules), and the restamp. An expense edit that changes neither type nor category keeps the stamped fund. Deposits keep their fund on edit and are translated between versions on a re-date; a back-dated plan contribution uses the plan's fund of that date. Tests: both probes exactly as described (custom `a`/`b` to `c`/`d` with `PATCH amount 400001`; 3 Warna Uang Zakat, Sederhana, edit by Rp1, new February Zakat), back-dated record, re-date across versions, import of a February statement after the change (custom and built-in), a rule and a manual recategorization on old rows, `POST /api/categorize`, a round trip back to 3 Warna Uang, deposits. |
| H2 | FIXED | `Timeline.carry_target(source, target, key)` maps a balance forward from the version that recorded it, never from the first version that ever had the key. `fund_summary` counts the rows of the month under the key stored on them, and `_carry_in` builds the opening balance version by version. Tests: the probe exactly as described (January 3 Warna Uang, March Sederhana, May 3 Warna Uang, income on 5 May) checked on `/api/funds/summary`, `/api/allocations`, and the dashboard, for May, June, and December; spending from the returned fund; four versions with edits, where earlier months stay identical and the total balance is conserved. |
| M1 | FIXED | `fund_warnings` maps what the basis month received to the funds of the newest version before comparing. Test with the review's December case. |
| M2 | FIXED | A dropped key that the request does not name follows the stored maps of the versions since it was last in use (`emas -> d -> f`) before aliases and the fallback. Test with the review's probe. |
| M3 | FIXED | Added the missing cases: edit, back-date, import, and recategorize before a change (H1); return to earlier keys in a later month (H2); reset monthly then carry over across a key change; negative balance in a reset-monthly fund; plan warning after a change (M1). |
| M4 | FIXED | A fund sent without `key` reuses the key of the current fund with the same name (case-insensitive); a new name still gets a slug. Test added. |
| L1 | DEFERRED | LOW: left alone as instructed. |
| L2 | DEFERRED | LOW: left alone as instructed. |
| L3 | DEFERRED | LOW: left alone as instructed. |
| L4 | DEFERRED | LOW: left alone as instructed. |
| L5 | DEFERRED | LOW: left alone as instructed. |
| L6 | DEFERRED | LOW: left alone as instructed (no PostgreSQL on this machine; the new code adds no new SQL constructs, only date-range sums and one `LIKE` on `settings.key`). |

Limits, also logged in `docs/ASSUMPTIONS.md`: versions replaced before this fix have no
category record, so a new or recategorized row dated inside them is traced back through
the key maps (where two funds were merged the fund with the same purpose is chosen); rows
already stamped are not touched. No schema change and no migration were needed.
