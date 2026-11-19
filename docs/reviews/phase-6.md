# Review: Phase 6 (Frontend)

Branch `phase-6`, commits `phase-5-done..acfe112` (13 commits, 64 files, frontend only plus
docs). Reviewed against `docs/PRD.md` (F1 to F9, sections 6 to 8), `docs/BUBUBOOK_BUILD.md`
(section 10, Phase 6) and `docs/DESIGN_NOTES.md`. No source code was changed. No network
was called. No script inside `docs/design-reference/` was run (`style.css` and `app.js`
were read as text).

How it was checked:

- `bash scripts/verify.sh` run once by the reviewer: `VERIFY OK`, exit 0 (ruff, ruff
  format, mypy, pytest 801 passed, eslint, prettier, typecheck, Vitest 15 files / 73 tests,
  `npm run build`).
- The backend was started on port 8797 with `BUBU_DATA_DIR` in a temp folder (never the
  project's `data/`), probed with curl, seeded with one income, two expenses, one plan and
  one reminder, opened in the desktop app's built-in browser at 360, 800, 1024, 1280 and
  1440 px in light and dark theme, then stopped. Port 8797 is free again.
- API types and calls were compared field by field with `backend/bububook/schemas` and
  `backend/bububook/api`; the built CSS and screens were compared with the design CSS and
  the page templates in `app.js`. Items marked "(by reading)" were not seen in the browser.

## Acceptance checks (run by the reviewer)

| Check | Result | Evidence |
|---|---|---|
| `npm run build` succeeds | PASS | Last step of `verify.sh`. `dist/` holds `index.html`, one CSS, two JS chunks (Recharts only in the `DetailRencana` chunk), the logo and three `woff2` files. |
| FastAPI serves the build | PASS | `/`, `/rencana/1`, `/pengaturan` answer 200 `text/html` with the built shell; the CSS answers `text/css`; `/api/nope` stays a JSON 404; `/api/health` reports `frontend_built: true`. See L12 for missing asset paths. |
| Vitest covers the mood component | PASS | `mascot/MoodCard.test.tsx`: senang, sedih, marah, Darurat support line, check-in note. |
| Vitest covers the transaction table | PASS | `components/TransactionTable.test.tsx`: listing, inline category, scope, Darurat, delete confirm, busy row. |
| 12 PRD screens exist and are routed | PASS | `App.tsx:83-115`. All twelve opened in the browser against the real API without a failed request. |
| Request and response shapes | PASS with M1 | Every path, method, query name, body field, response field and enum literal in `api/endpoints.ts` and `api/types.ts` matches the backend. Only the 422 error body is not understood (M1). |
| Expense in under 10 seconds from the dashboard | PASS | `Beri makan Bubu` opens `/catat`; the amount field has focus (seen: `document.activeElement` is `catat-amount`), type is pengeluaran, date is today, scope is the last one, category is automatic, Enter saves. |
| Income split, Emas first, per-income override | PASS | Probe: income Rp10.000.001 gives Emas Rp1.000.001, Merah Rp6.000.000, Biru Rp2.000.000, Hijau Rp1.000.000; `splitAmount` gives the same. Emas is listed first with a "first" pill. The custom split blocks saving until the shares total the income, and the backend refuses a wrong total with a clear message. |
| Strategy editor rules | PASS (function), FAIL (layout, H1) | Save is off unless exactly 10.000 basis points, 2 to 8 Pos Dana, names filled; `Dimodifikasi` pill, `Kembalikan ke 3 Warna Uang`, month input. Tests cover a total off by 0,01. |
| Pos Dana bars | PASS | Allocated, used, remaining, percent; an overspent Uang Merah was seen in coral with Bubu's comment and the Darurat note. |
| Plans | PASS | Required monthly saving, `Sesuai rencana` / `Tertinggal`, ring, planned vs actual line, checklist, `Setor ke rencana ini`, milestone shown until dismissed (seen at 25%). |
| Dashboard | PASS (content), FAIL at 360px (H3) | Three mood states (tests), both meters, streak, month summary, reminders with due/overdue, check-in `tidak ada transaksi hari ini`. |
| Darurat flag and supportive message | PASS | Checkbox on expense and deposit, hint, `peduli` artwork and support line seen on Beranda (see L8). |
| Tips Keuangan | PASS | Renders with an empty list and with a failed load; empty and non-web URLs hidden; `target="_blank"` with `rel="noopener noreferrer"`; the page only calls `GET /api/tips/links`. `content/links.json` URLs are all empty. |
| Nothing leaves the machine | PASS | Network log of all screens shows only `127.0.0.1:8797`. `dist/` contains no CDN, Google Fonts, analytics or remote image; the only `https://` strings are error-message links inside React Router, Redux and Recharts code, never fetched. Plus Jakarta Sans is bundled. |
| Nothing written under Coach Ferra Trisiana's name | PASS | `i18n/id.ts:648-664`: the three onboarding cards state only the PRD table (names, percentages, purposes, Emas first). The only other mentions are the credit line (`id.ts:8`) and the Tips subtitle (`id.ts:684`). No quote, bio or advice. |
| Money handling | PASS with M2, L1, L2 | Integers end to end; `33,33` becomes 3333 basis points; `Rp1.250.000` formatting; `1.250.000`, `1250000`, `1,5jt`, `25rb` parse; negative refused; zero refused by every form and by the backend. |
| Strings in `i18n/id.ts`, Bahasa Indonesia | PASS | No hard-coded sentence found in pages or components (only icons and separators). Tone is warm; no shaming line found. |
| Accessibility basics | PASS with H2 | Labels or `aria-label` on inputs, real buttons and links, `role="alert"` / `status`, focus ring kept, reduced-motion rule present. Dark theme contrast fails on active items (H2). |

## CRITICAL

None.

## HIGH

### H1. Strategy editor rows collapse between 521px and about 1300px (design, responsive)
- File: `frontend/src/components/StrategyEditor.tsx:180` (used inside the `.grid-2` of
  `frontend/src/pages/StrategiAlokasi.tsx:53,149`).
- From `xs` (521px) the row is `34px minmax(0,1fr) 78px auto auto`. The two `auto` tracks
  (the "Bawa sisa ke bulan depan" label and "Hapus") are sized first, and the editor card
  is only half of the page down to 521px. Measured in the browser: the Pos Dana name input
  is 17px wide (padding only, no text visible) at 800px and at 1024px, 66px at 1280px,
  146px at 1440px. On a tablet and on a small laptop the user cannot see or edit the name
  of a Pos Dana, and the checkbox label wraps to five lines.
- Fix: keep the wrapped three-column layout until `xl`, for example
  `grid-cols-[34px_minmax(0,1fr)_78px] xl:grid-cols-[34px_minmax(120px,1fr)_78px_auto_auto]`
  with the checkbox label and the remove button on a second line below `xl`
  (`col-span-2` and `col-span-1`); or make the editor card full width (`span-2`). Add a
  minimum width to the name column.

### H2. Dark theme: the selected chip is blank and the active sidebar item is unreadable (design, accessibility)
- File: `frontend/src/index.css:168-170` and `:600-603` against `:175-178` and `:604-609`.
- `html.dark .nav-link` and `html.dark .chip` set only `color` and have higher specificity
  than `.nav-link.active` and `.chip.active`, which still set the light background.
  Measured: active chip text `rgb(230,239,231)` on `rgb(232,242,233)` (invisible), active
  nav label `rgb(172,187,175)` on `rgb(228,241,232)` (contrast about 1,7). Seen on Catat
  Transaksi: the selected scope chip is an empty white pill. It affects every chip group
  (scope, templates, filters) and the sidebar on all screens in dark theme.
- Fix: scope the dark overrides to inactive items
  (`html.dark .nav-link:not(.active)`, `html.dark .chip:not(.active):not(:hover)`), or add
  `html.dark .nav-link.active{color:#255b3f}` and `html.dark .chip.active,
  html.dark .chip:hover:not(:disabled){color:#2a6a48}`. Add a test or a contrast check.

### H3. Beranda at 360px: the month totals are cut off (design, responsive)
- File: `frontend/src/pages/Beranda.tsx:122-142`, `frontend/src/index.css:1051-1067`
  (`.grid-3.keep-3`), `.kpi{overflow:hidden}`.
- At 360px the three KPI cards stay in one row with 83px of room each. Measured:
  `Rp10.000.001` needs 102px, `Rp7.298.000` 93px, `Rp2.702.001` 91px. The screen shows
  "Rp10.000.00", a different amount, for any total from Rp1.000.000 up. PRD section 8 asks
  for 360px, and these are the main numbers of the dashboard.
- Fix: below about 400px stack the three cards (`grid-template-columns:1fr`) or drop the
  metric to a size that fits and allow wrapping (`overflow-wrap:anywhere`, no clipping);
  never clip a rupiah amount.

## MEDIUM

### M1. Validation errors from the backend are shown as the generic message
- File: `frontend/src/api/client.ts:16-28`; backend `backend/bububook/main.py:106-108`
  handles only `DomainError`.
- A Pydantic 422 has `detail` as a list, which the client drops. Seen in the probe:
  `{"detail":[{"type":"greater_than",...}]}`. Reachable from the UI: the import mapping
  with neither debit nor credit column (`pages/Impor.tsx:124-126`), a non-numeric plan id
  in the URL (`pages/DetailRencana.tsx:97-98`), dates before 1970.
- Fix: in `client.ts` map a list `detail` to a friendly Indonesian line (first item's
  field name through an `id.ts` table), and validate those three cases in the form first.

### M2. `1.500rb` is read as Rp1.500, not Rp1.500.000
- File: `frontend/src/lib/money.ts:56-59`.
- With a suffix, a dot is taken as a decimal mark: `1.500rb` becomes 1,5 x 1.000. Everywhere
  else in the same parser a dot groups thousands, and an Indonesian user reads `1.500rb` as
  1.500 ribu. The amount is saved a thousand times too small without any warning. No test.
- Fix: with a suffix accept only a comma as the decimal mark; treat `\d{1,3}(\.\d{3})+`
  before a suffix as grouped thousands, and refuse other dotted forms. Add tests for
  `1.500rb`, `1.5jt`, `2.500 ribu`.

### M3. Rules and category mapping cannot be managed from the UI
- Files: `frontend/src/api/endpoints.ts` (no call to `GET /rules`, `DELETE /rules/{id}`,
  `POST/PATCH/DELETE /categories`).
- A correction can become a rule (`pages/RiwayatTransaksi.tsx`), but a wrong rule can never
  be seen or removed, and a category's Pos Dana (PRD F2 rule 3) cannot be changed or a
  category added. The backend already has the endpoints.
- Fix: add a "Aturan kategori" card (list, delete) and a category list with the Pos Dana
  select to Pengaturan or Riwayat Transaksi.

### M4. Brand mark shows a cropped wordmark (design)
- File: `frontend/src/components/AppShell.tsx:4,58`. Seen in the browser: the 38px mark is
  a slice of `bububook-logo.webp` (text "Bubu") next to the word "BubuBook". The design
  uses `bubu-avatar.webp` in `.brand .mark`.
- Fix: use the mascot pack's `avatar` asset (already loaded) in the mark.

### M5. Sidebar footer card is not pinned to the bottom (design, by reading)
- File: `frontend/src/components/AppShell.tsx:123`: the utility `mt-4` overrides
  `.side-footer{margin-top:auto}` (`index.css:197`). Fix: remove `mt-4`.

### M6. Dark theme: muted text on surfaces that stay light (design, by reading)
- File: `frontend/src/index.css:439` (`.callout`), `:474` (`.drop`); only `.hero .muted` is
  pinned (`:401`). `.muted` turns `#acbbaf` on cream. Affected:
  `pages/CatatTransaksi.tsx:355`, `components/PlanForm.tsx:124,129`, `pages/Impor.tsx:391`.
- Fix: `.callout .muted,.drop .muted{color:#758179}`.

### M7. Beranda drops the "Transaksi terbaru" row of the design (design)
- File: `frontend/src/pages/Beranda.tsx:209-249`. Design `06-dashboard` ends with a
  two-card row (recent transactions table, Bubu's message); the build has one full-width
  reminders card. Reminders are PRD; losing the recent rows is not explained.
- Fix: a `grid-2` with a three-row recent transactions card beside the reminders.

### M8. Riwayat Transaksi: edit form does not follow design 14 (design, by reading)
- File: `frontend/src/pages/RiwayatTransaksi.tsx:49-81`. Design `14-detail-transaction` is
  a `grid g2`: form card plus a "Sumber & status" card of settings rows. The build is an
  inline `grid-3` form with the buttons as a loose fourth cell.
- Fix: `grid-2` with the form left and source, categorised-by, Darurat rows right.

### M9. Riwayat Transaksi at 360px: the inline scope select shows two letters (design)
- File: `frontend/src/components/TransactionTable.tsx` (scope `<select>` in the row).
  Seen: "Pr", "Ke" instead of Pribadi, Keluarga. Fix: `min-width:104px` on the inline
  selects (the table already scrolls sideways).

### M10. Impor: the result is one sentence instead of the three KPI cards (design, by reading)
- File: `frontend/src/pages/Impor.tsx:309-322`. Design `12-review` shows Dibaca, Duplikat,
  Perlu dicek as `.kpi` cards. Fix: `grid-3 keep-3` of `Kpi` with `row_count`,
  `duplicate_count`, `skipped_count` (and see H3 for the width).

### M11. Rencana Keuangan: create form is not the two-card layout (design, by reading)
- File: `frontend/src/pages/RencanaKeuangan.tsx:118-128`, `components/PlanForm.tsx:122-131`.
  Design `18-new-plan` is a `grid g2`: form card plus a card with the compact Bubu hero and
  the estimate as a `.metric`. Fix: wrap in `grid-2` and move the estimate to that card.

## LOW

- **L1.** `frontend/src/lib/money.ts:52,62`: `1,5` is accepted and rounded to Rp2. Fix:
  refuse decimals other than `,00` when there is no suffix.
- **L2.** `frontend/src/lib/money.ts:94`: `amount * percent` passes 2^53 above about
  Rp900 miliar, so the preview can differ from the backend by a rupiah. Fix: use `BigInt`
  or split as `Math.floor(amount / 10000) * percent + ...`, or cap the input.
- **L3.** `frontend/src/pages/CatatTransaksi.tsx:91-103`: the preview uses the active
  strategy, while the backend splits with the strategy that covers the transaction date. A
  back-dated income after a strategy change previews a different split than is saved (the
  saved panel then shows the real one). Fix: ask the backend for the preview, or say that
  the preview is for today's strategy when the date is in another month.
- **L4.** `frontend/src/components/StrategyEditor.tsx:163`: `fund.percent / 100` prints
  `33.33` with a dot. Fix: `formatPercentInput(fund.percent)`.
- **L5.** `frontend/src/pages/Impor.tsx:501`: `created_at` is UTC; a file imported between
  00:00 and 06:59 WIB is listed under the day before. Fix: format through `new Date()`.
- **L6.** `frontend/src/pages/Impor.tsx:163` (uncertain): the header-row select offers rows
  1 to 10 while the backend allows more; a guessed row above 10 would show as "no header"
  but still be sent. Fix: add the guessed row to the options.
- **L7.** Pengaturan can add an account but not rename or delete one
  (`PATCH/DELETE /accounts/{id}` unused).
- **L8.** `frontend/src/mascot/MoodCard.tsx:63-66`: with a Darurat expense the bubble and
  the support line say the same sentence twice ("Yang penting kamu sehat dan aman dulu").
  Fix: hide `support` when `message` already contains it, or show only one.
- **L9.** `frontend/src/api/client.ts:22`: an English `"Not Found"` detail would be shown
  as is. Fix: map 404 without a domain message to an `id.ts` line.
- **L10.** `frontend/src/i18n/id.ts:697`: leftover `// @@sections` marker.
- **L11.** Tests missing: `1.500rb` and `1,5` in `money.test.ts`; `AmountInput` on its own;
  Pendapatan edit, delete, `Sudah diterima`; the 422 path of `client.ts`; the `rel`
  attribute in `TipsKeuangan.test.tsx` if not asserted; anything for dark theme or widths
  (H1 to H3 passed every test).
- **L12.** `backend/bububook/main.py:110-125` (earlier phase, shows up now that a lazy
  chunk exists): a missing `/assets/*.js` answers 200 with `index.html`, so a stale tab
  after a rebuild fails to load `DetailRencana` with a MIME error instead of a 404. Fix:
  404 for unknown paths under `assets/`, and an error boundary around the lazy route.
- **L13.** `frontend/src/components/PlanForm.tsx:37-39` and
  `frontend/src/pages/DetailRencana.tsx:297`: the estimate and the milestone amounts are
  computed in the browser (`Math.ceil`, `Math.round`) and can differ by a rupiah or a month
  from the backend's `required_monthly`. Fix: label it "perkiraan" (done for the form) and
  use integer division for milestones.

Design LOW items (D1 to D19) are listed in the next section and counted here as LOW.

## Design mismatches

Tokens: every `:root` and dark value in `index.css:11-55` equals the design (colors, radius
20px, shadows, 13px / 1.6, Plus Jakarta Sans). Breakpoints 1150 / 800 / 520, sidebar
245 / 225px, bottom nav 66px with the raised 55px round Bubu, hero, bubble, buttons, pills,
tabs, fields, progress, bar rows, donut (112px, 15px band), tables, plan cards, stepper,
drop zone, empty state and toast match the design rules. Bubu per mood: senang, lapar (for
sedih), marah, peduli, waspada, santai, hero, avatar, with `multiply` on light surfaces, as
DESIGN_NOTES prescribes. No horizontal page scroll at 360px on any screen (measured).

| # | Screen (design page) | Mismatch | Severity | Fix |
|---|---|---|---|---|
| 1 | Beranda (`06`, `07`) | Month totals clipped at 360px (H3) | HIGH | Stack or shrink the KPI row below 400px |
| | | Recent transactions row dropped (M7) | MEDIUM | `grid-2`: recent rows + reminders |
| | | D9: `Beri makan Bubu` twice (`Beranda.tsx:78,108`) | LOW | Keep the hero button, make the header one outline or remove it |
| 2 | Catat Transaksi (`10`) | Selected scope chip blank in dark (H2) | HIGH | See H2 |
| | | Muted text on light callout in dark (M6) | MEDIUM | See M6 |
| | | D10: empty `<label>` above the Darurat check (`CatatTransaksi.tsx:319`) | LOW | Put `.check` straight in `.field` |
| 3 | Riwayat Transaksi (`13`, `14`) | Edit form layout (M8) | MEDIUM | `grid-2` with status card |
| | | Scope select truncated at 360px (M9) | MEDIUM | `min-width` on inline selects |
| 4 | Impor (`11`, `12`) | Result as a sentence, not KPI cards (M10) | MEDIUM | Three `Kpi` cards |
| | | D11: row of grey source pills under the drop zone dropped (`Impor.tsx:413-432`) | LOW | Add neutral format pills (CSV, XLSX, PDF), no bank names without samples |
| 5 | Strategi Alokasi (`16`, closest) | Editor rows collapse 521 to 1300px (H1) | HIGH | See H1 |
| | | D12: bar rows plus table instead of one card per Pos Dana (`StrategiAlokasi.tsx:107-142`) | LOW | Optional `grid-3` of fund cards |
| 6 | Pencatatan Alokasi (`24`, closest) | D13: no KPI trio on top | LOW | Income, allocated, used as `Kpi` |
| 7 | Rencana Keuangan (`17`, `18`) | Create form layout (M11) | MEDIUM | `grid-2` with estimate card |
| | | D14: plan icon fixed to two emoji (`RencanaKeuangan.tsx:35`) | LOW | Icon per plan or by name |
| 8 | Detail Rencana (`19`, `20`) | D15: milestone rows have no title, only the amount (`DetailRencana.tsx:296-298`) | LOW | `<strong>` title + muted amount |
| | | D3: `.milestone .num` 38px / 10px vs 34px (`index.css:793-800`) | LOW | 34px, inherit size |
| | | D4: chart box 230px flat vs 210px gradient (`index.css:773-779`) | LOW | 210px, `linear-gradient(#fff,#fafdfa)` |
| | | D18: default Recharts tooltip in dark (`PlanCharts.tsx:72`, by reading) | LOW | Set `contentStyle` / `labelStyle` |
| 9 | Pendapatan (`26`, closest) | None found; follows the DESIGN_NOTES prescription | | |
| 10 | Pengaturan (`28`, `29`, `30`) | D7: theme as tabs in a settings row, pushed off-centre by `.tabs{margin-bottom:16px}`; `.switch` not ported (`Pengaturan.tsx:37-40`) | LOW | `marginBottom:0` or port `.switch` |
| | | D16: storage KPI row dropped; `<code>` unstyled (`Pengaturan.tsx:169,290`) | LOW | Style `code`; optional KPI row |
| 11 | Onboarding (`05`, `04`) | D17: two "finish" buttons on the last step (`Onboarding.tsx:215,230`) | LOW | Keep one skip |
| 12 | Tips Keuangan (none) | D8: santai image without `multiply` or radius shows as a cream box (`TipsKeuangan.tsx:78`) | LOW | `mix-blend-multiply`, normal + radius in dark |
| | Shared (all screens) | Active sidebar item unreadable in dark (H2) | HIGH | See H2 |
| | | Brand mark is a cropped wordmark (M4) | MEDIUM | Use the avatar |
| | | Sidebar footer not pinned (M5) | MEDIUM | Remove `mt-4` |
| | | D1: double focus ring on inputs, gold outline plus green ring (`index.css:84,656`) | LOW | `.input:focus-visible{outline:none}` |
| | | D2: `html.dark .side-footer img` gets a 16px radius, the round avatar turns square (`index.css:469-473`) | LOW | Split the selector |
| | | D5: `.grid-3.keep-3` hides `.kpi-icon` and uses an 8px gap at 520px (`index.css:1051-1067`) | LOW | Settle together with H3 |
| | | D6: `.callout.rose` gained a border and text color from `.danger-band` (`index.css:448-452`) | LOW | Background only, or use `.danger-band` |
| | | D19: 13px set on `html`, so `rem` and Tailwind spacing shrink (`index.css:61`) | LOW | Set it on `body`, or note it in DESIGN_NOTES |

Design mismatch count: HIGH 3 (H1, H2, H3), MEDIUM 8 (M4 to M11), LOW 19 (D1 to D19).

## Totals

CRITICAL 0, HIGH 3, MEDIUM 11, LOW 32 (L1 to L13 and D1 to D19).

VERDICT: FIX

## Fixes applied

Fixed on branch `phase-6` after the review. `bash scripts/verify.sh` passes (`VERIFY OK`, exit 0; Vitest 17 files, 90 tests).
Seen in the built-in browser against the built frontend and a backend on port 8797 with
`BUBU_DATA_DIR` in a temp folder (stopped afterwards): Beranda at 360px and 460px, Strategi
Alokasi at 800, 1024, 1280 and 1440px, Catat Transaksi in the dark theme at 1280px, Riwayat
Transaksi at 360px.

| Finding | Status | What was done |
|---|---|---|
| H1 Strategy editor rows collapse | FIXED | `StrategyEditor.tsx`: the five-column row is a container query on the row list (`@min-[520px]`), with `minmax(140px,1fr)` for the name; below it the row wraps to two lines. Measured name width: 112px at 800px, 176px at 1024px, 285px at 1280px, 365px at 1440px (was 17, 17, 66, 146). Test: `StrategyEditor.test.tsx` (row layout). |
| H2 Dark theme: active chip and sidebar item | FIXED | `index.css`: `html.dark .nav-link:hover/.active`, `html.dark .chip.active/:hover` and `html.dark .nav-import` now carry the light-surface colors. Measured: chip `rgb(42,106,72)` on `rgb(232,242,233)`, nav `rgb(37,91,63)` on `rgb(228,241,232)`. Test: `theme.test.ts` computes the WCAG contrast (at least 4.5) from the stylesheet. |
| H3 Beranda totals clipped at 360px | FIXED | `index.css`: `.grid-3.keep-3` keeps three columns only from 441px to 520px; below it the cards stack at the normal size, and `.kpi .metric` wraps (`overflow-wrap:anywhere`). Measured at 360px: `scrollWidth` equals `clientWidth` (302px) for `Rp10.000.001`; at 460px 116px, one line. Test: `theme.test.ts`. This also settles D5 for the stacked case. |
| M1 422 shown as the generic message | FIXED | `api/client.ts` maps a list `detail` to `Isian "<field>" belum pas...` through `id.errors.fields`. Form checks: the import mapping refuses "neither debit nor credit" before sending; Detail Rencana shows "not found" for a non-numeric id without a request; date inputs have `min`/`max`. Tests: `api/client.test.ts`, `Impor.test.tsx`, `Rencana.test.tsx`. |
| M2 `1.500rb` read as Rp1.500 | FIXED | `lib/money.ts`: with a suffix a dot only groups thousands, a comma is the decimal mark, other dotted forms (`1.5jt`) are refused. Tests in `money.test.ts` (`1.500rb`, `2.500 ribu`, `1.5jt`, ...). |
| M3 Rules and category mapping not manageable | DEFERRED | A new feature (list and delete rules, add categories, change a category's Pos Dana: five unused endpoints, a new card, forms and strings), not a small and safe fix. To be planned as its own task. |
| M4 Brand mark is a cropped wordmark | FIXED | `AppShell.tsx` uses the mascot pack's `avatar` (cat-face fallback while loading). Test: `App.test.tsx`. |
| M5 Sidebar footer not pinned | FIXED | Removed `mt-4`; `.side-footer{margin-top:auto}` applies. Test: `App.test.tsx`. |
| M6 Dark theme: muted text on light surfaces | FIXED | `.callout .muted,.drop .muted{color:#758179}` next to `.hero .muted`. Test: `theme.test.ts`. |
| M7 Beranda without "Transaksi terbaru" | FIXED | `Beranda.tsx`: a `grid-2` with the three newest transactions beside the reminders. Test: `App.test.tsx`. |
| M8 Riwayat edit form vs design 14 | FIXED | `RiwayatTransaksi.tsx`: `grid-2` with the form card and a "Sumber & status" card (source, categorised by, Darurat). Test: `RiwayatTransaksi.test.tsx`. |
| M9 Scope select truncated at 360px | FIXED | `.table-wrap td select.input{min-width:104px}`. Measured 104px at 360px, no page scroll. Test: `theme.test.ts`. |
| M10 Import result as a sentence | FIXED | `Impor.tsx`: `grid-3 keep-3` of three `Kpi` cards (Dibaca, Duplikat, Perlu dicek) above the sentence. Test: `Impor.test.tsx`. |
| M11 Create plan form not two cards | FIXED | `PlanForm.tsx` has a split layout (`splitTitle`): form card plus a card with the compact Bubu hero and the estimate as a `.metric`; `RencanaKeuangan.tsx` uses it. The edit form on Detail Rencana keeps the single-card layout. Test: `Rencana.test.tsx`. |
| L1 to L13, D1 to D19 | DEFERRED | LOW: left alone as instructed. (L11 is partly covered by the new tests for `1.500rb`, the 422 path, the dark theme and the widths.) |

Design mismatches at MEDIUM or above, by row of the table above:

| Screen | Mismatch | Status |
|---|---|---|
| Beranda | Month totals clipped at 360px (H3) | FIXED |
| Beranda | Recent transactions row dropped (M7) | FIXED |
| Catat Transaksi | Selected scope chip blank in dark (H2) | FIXED |
| Catat Transaksi | Muted text on light callout in dark (M6) | FIXED |
| Riwayat Transaksi | Edit form layout (M8) | FIXED |
| Riwayat Transaksi | Scope select truncated at 360px (M9) | FIXED |
| Impor | Result as a sentence, not KPI cards (M10) | FIXED |
| Strategi Alokasi | Editor rows collapse 521 to 1300px (H1) | FIXED |
| Rencana Keuangan | Create form layout (M11) | FIXED |
| Shared | Active sidebar item unreadable in dark (H2) | FIXED |
| Shared | Brand mark is a cropped wordmark (M4) | FIXED |
| Shared | Sidebar footer not pinned (M5) | FIXED |

Not seen in the browser after the fix (covered by tests only): the import result cards, the
edit form of Riwayat Transaksi, the create form of Rencana Keuangan, the drop zone in the dark
theme.
