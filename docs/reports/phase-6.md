# Phase 6 report: frontend

Branch `phase-6`. All twelve PRD screens are built in React and wired to the API.
The phase was done in two sittings: the first built the design system, the app shell,
the API client, and screens 1 to 5, and left screens 6 to 9 uncommitted; the second
reviewed and committed those, then built Pengaturan, Onboarding, and Tips Keuangan.

## What was built

**Foundation**
- Design system ported from `docs/design-reference/.../assets/style.css` into
  `frontend/src/index.css` (tokens, cards, hero, buttons, pills, chips, tabs, fields,
  progress, donut, tables, stepper, drop zone, toast, light and dark theme) and
  `components/ui.tsx`. Plus Jakarta Sans is bundled with the build
  (`@fontsource-variable`); nothing loads from Google Fonts or a CDN.
- App shell (`components/AppShell.tsx`): sidebar with only the PRD screens, top bar,
  mobile top bar and bottom nav with the raised round Bubu, from 360px to desktop.
- API client (`api/client.ts`, `endpoints.ts`, `types.ts`, `useLoad.ts`), all strings in
  `i18n/id.ts`, rupiah formatter and parser in `lib/money.ts`.
- Bubu pictures come from the active mascot pack through `GET /api/mascots`
  (`mascot/MascotContext.tsx`); no mascot file is bundled.

**Screens**
1. Beranda: Bubu with speech bubble, Kenyang and Disiplin meters, streak, month
   summary, Pos Dana bars, plans, due reminders, `Beri makan Bubu`, milestone callout.
2. Catat Transaksi: type, scope, Darurat flag, income split preview (Emas first),
   custom split.
3. Riwayat Transaksi: search and filters, inline category, scope, and Darurat edits,
   rule suggestion.
4. Impor: drop zone, history, column mapping confirmation.
5. Strategi Alokasi: editor with the 100% rule, templates, `Dimodifikasi` label,
   `Kembalikan ke 3 Warna Uang`.
6. Pencatatan Alokasi: ledger per income and per Pos Dana, custom split of one income,
   CSV export.
7. Rencana Keuangan: plan cards with badge and required monthly saving, Pos Dana
   warning, create form.
8. Detail Rencana: progress ring, planned vs actual line (Recharts, loaded only on this
   screen), monthly checklist (done, missed, pending, upcoming), milestones,
   `Setor ke rencana ini`, edit and archive, milestone celebration shown once.
9. Pendapatan: reminders with due and overdue pills, `Sudah diterima`, add, edit,
   delete.
10. Pengaturan: theme (light/dark), link to Strategi Alokasi, mood thresholds, AI
    provider as the backend reports it (read-only), mascot pack picker, data folder
    and port, export (transactions CSV built in the browser, allocation CSV from the
    backend), manual backup instructions, accounts list and add form.
11. Onboarding: four steps (meet Bubu; three 3 Warna Uang cards with the split example;
    keep or adjust the split, templates included; first account, may be skipped).
    Shown on the first run only.
12. Tips Keuangan: one large card per configured channel from `GET /api/tips/links`,
    empty or non-web URLs hidden, new tab with `rel="noopener noreferrer"`, Bubu note
    when nothing is configured or the list cannot be loaded.

No backend code was changed in this phase.

## Acceptance checks

| Check (build spec, Phase 6) | Result |
|---|---|
| All screens listed in the PRD wired to the API | PASS (12 of 12) |
| `npm run build` succeeds | PASS |
| FastAPI serves the build | PASS: backend started on port 8799 with `BUBU_DATA_DIR` in a temp folder; `/`, `/pengaturan`, and `/rencana/1` answered 200 `text/html` with the built `index.html`; `/api/health` reported `frontend_built: true`. Onboarding, Pengaturan, and Tips were also opened in a browser at desktop width and 360px (no horizontal scroll, only local requests). |
| Vitest covers the mood component | PASS (`mascot/MoodCard.test.tsx`) |
| Vitest covers the transaction table | PASS (`components/TransactionTable.test.tsx`) |
| Rupiah formatter and parser tested | PASS (`lib/money.test.ts`) |
| Strategy editor 100% rule tested | PASS (`components/StrategyEditor.test.tsx`) |
| Tips page hides empty links | PASS (`pages/TipsKeuangan.test.tsx`) |
| No Google Fonts or CDN at runtime | PASS (font files are in `dist/assets`; network log showed only `127.0.0.1`) |
| Nothing written under Coach Ferra Trisiana's name | PASS (onboarding cards hold only the PRD table plus the credit line; Tips cards show only what `content/links.json` holds) |

## Verify output (`bash scripts/verify.sh`)

`VERIFY OK: all checks passed`, exit code 0.

| Step | Result |
|---|---|
| backend: ruff check | PASS |
| backend: ruff format --check | PASS |
| backend: mypy | PASS (105 source files) |
| backend: pytest | PASS (801 passed, 79s) |
| frontend: eslint | PASS |
| frontend: prettier --check | PASS |
| frontend: typecheck | PASS |
| frontend: vitest | PASS (15 files, 73 tests) |
| frontend: build | PASS |

The Vitest step runs with `pool: "threads"`, `maxWorkers: 2`, and 20 second test and
hook timeouts (`frontend/vite.config.ts`) to stay steady on a busy machine; no test
was relaxed. The "worker start timeout" seen once earlier did not come back in the
runs of this sitting, but it was not reproduced on purpose either.

## Screens and their design

| # | PRD screen | Design page followed | Known visual difference |
|---|---|---|---|
| 1 | Beranda | `06-dashboard`, `07-moods` | Three moods instead of six; budget rows are Pos Dana bars; meters, streak, reminders added. |
| 2 | Catat Transaksi | `10-record` | Type, scope, Darurat, and split preview added; the design's wallet is the PRD scope. |
| 3 | Riwayat Transaksi | `13-transactions`, `14-detail-transaction` | Edits are inline in the table; there is no separate detail page. |
| 4 | Impor | `11-import`, `12-review` | History list and column mapping step added; review is part of the same screen. |
| 5 | Strategi Alokasi | `16-budget` (closest) | No real design: built from bar rows, cards, chips. |
| 6 | Pencatatan Alokasi | `24-reports` (closest) | No real design: tables and bar rows; no "Vonis Bubu" or findings cards. |
| 7 | Rencana Keuangan | `17-plans`, `18-new-plan` | The create form is on the list screen, not a separate page; no emoji picker. |
| 8 | Detail Rencana | `19-plan-detail`, `20-simulation` | The chart is a Recharts line chart, not the static `.mini-chart` SVG; no simulation sliders. |
| 9 | Pendapatan | `26-calendar` (closest) | No real design: a reminder list with pills, no month grid. |
| 10 | Pengaturan | `28-profile`, `29-ai-settings`, `30-storage` | One page of cards instead of three pages; no profile fields; AI is read-only; theme is tabs, not a select; no KPI row on storage. |
| 11 | Onboarding | `05-welcome`, `04-setup` | Four steps instead of three; the method cards, split example, split editor, and account form sit under the hero; no data folder or AI wizard (both come from `.env`). |
| 12 | Tips Keuangan | none | No design: cards in the same visual language. |

Design pages `01`, `02`, `03`, `08`, `09`, `15`, `21`, `22`, `23`, `25`, `27`, `31`,
`32` were not built (not in the PRD).

## Skipped or uncertain

- **Backup download**: the backend has no backup endpoint and no transaction export
  endpoint. Pengaturan builds the transaction CSV in the browser and explains the
  manual backup (copy the data folder); nothing is faked. Logged in
  `docs/ASSUMPTIONS.md`.
- **Tips Keuangan cards**: `content/links.json` ships with empty URLs (the channel
  addresses are an open PRD question), so a fresh install shows Bubu's note and no
  card. The cards were checked in tests with example URLs only.
- **Visual comparison** was done by eye for Onboarding, Pengaturan, and Tips in this
  sitting (light theme, desktop and 360px). The screens from the first sitting and the
  dark theme of the three new screens were not looked at in a browser again.
- **AI provider, data folder, port** are shown but cannot be changed from the screen;
  they are set in `.env`.
- The mascot pack picker was tested with two packs in Vitest; only the `bubu` pack is
  installed, so switching was not tried against the real backend.
- The onboarding flag is per browser (`localStorage`); a second browser on a book that
  already has an account or a transaction skips onboarding, an empty book shows it again.
