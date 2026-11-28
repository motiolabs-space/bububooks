# BubuBook Design Notes

Source: `docs/BubuBook_32_Halaman_HTML_Prototype.zip`, extracted to
`docs/design-reference/BubuBook_HTML_32_Halaman/`. Nothing inside it was executed.

The prototype is a static, UI-only demo: 32 thin HTML shells in `pages/`, each of
which sets `window.BB_PAGE` and lets `assets/app.js` render the screen from
template strings. Data is hard-coded demo data in `localStorage`. Treat it as the
visual source of truth only; behavior comes from the PRD.

## Files

| Path | What it is |
|---|---|
| `index.html` | Public landing (same renderer as `pages/01-landing.html`) |
| `DAFTAR_HALAMAN.html` | Index of all 32 pages |
| `pages/NN-<id>.html` | One shell per screen |
| `assets/style.css` | The whole design system (16 KB, single file) |
| `assets/app.js` | Renderer, navigation, demo interactions (do not port wholesale) |
| `assets/bubu-*.webp` | Bubu artwork per mood, plus hero and avatar |
| `assets/bububook-logo.webp` | Logo |

## Screens (32)

| # | File id | Title in design | Nav group | PRD screen |
|---|---|---|---|---|
| 01 | landing | Landing Page Publik | Akses & Onboarding | none (not in PRD) |
| 02 | login | Login / Buka Brankas | Akses & Onboarding | none (login is a PRD non-goal) |
| 03 | register | Registrasi / Profil Lokal | Akses & Onboarding | none (login is a PRD non-goal) |
| 04 | setup | Setup Folder Data & AI | Akses & Onboarding | 11 Onboarding (data folder part) / 10 Pengaturan |
| 05 | welcome | Kenalan dengan Bubu (3-step onboarding) | Akses & Onboarding | 11 Onboarding |
| 06 | dashboard | Dashboard Keuangan | Dashboard & Bubu | 1 Beranda |
| 07 | moods | Status Bubu | Dashboard & Bubu | 1 Beranda (mood states) |
| 08 | house | Rumah Bubu | Dashboard & Bubu | none |
| 09 | rewards | Aktivitas & Reward | Dashboard & Bubu | none (streak shown on Beranda) |
| 10 | record | Catat Transaksi | Keuangan | 2 Catat Transaksi |
| 11 | import | Impor Mutasi (drag-and-drop) | Keuangan | 4 Impor |
| 12 | review | Review Hasil Impor | Keuangan | 4 Impor (mapping confirmation, needs review) |
| 13 | transactions | Riwayat Transaksi (search, filter) | Keuangan | 3 Riwayat Transaksi |
| 14 | detail-transaction | Detail / Edit Transaksi | Keuangan | 3 Riwayat Transaksi (edit) |
| 15 | wallets | Dompet Keuangan (Pribadi / Keluarga / Bisnis) | Keuangan | none (scope filter only) |
| 16 | budget | Pos Anggaran | Keuangan | 5 Strategi Alokasi (closest) |
| 17 | plans | Daftar Rencana | Rencana | 7 Rencana Keuangan |
| 18 | new-plan | Buat / Edit Rencana | Rencana | 7 Rencana Keuangan (create form) |
| 19 | plan-detail | Detail Rencana Menikah | Rencana | 8 Detail Rencana |
| 20 | simulation | Simulasi Target | Rencana | 8 Detail Rencana (planned vs actual chart) |
| 21 | emergency | Dana Darurat & Proteksi | Rencana | none |
| 22 | chat | Ngobrol dengan Bubu | AI & Laporan | none |
| 23 | ai-review | Review Kategori AI | AI & Laporan | none |
| 24 | reports | Laporan Bulanan | AI & Laporan | 6 Pencatatan Alokasi (closest, monthly view) |
| 25 | trends | Analisis Pengeluaran | AI & Laporan | none |
| 26 | calendar | Kalender Pendapatan | AI & Laporan | 9 Pendapatan (closest) |
| 27 | insights | Insight AI | AI & Laporan | none |
| 28 | profile | Profil & Preferensi (theme toggle) | Pengaturan | 10 Pengaturan |
| 29 | ai-settings | Model AI & Integrasi | Pengaturan | 10 Pengaturan (AI provider) |
| 30 | storage | Penyimpanan & Backup | Pengaturan | 10 Pengaturan (data folder, export, backup) |
| 31 | addons | Galeri Add-on | Pengaturan | 10 Pengaturan (mascot pack picker only) |
| 32 | security | Keamanan & Audit | Pengaturan | none |

## PRD screens and their design

| PRD screen | Design reference | Notes |
|---|---|---|
| 1 Beranda | `06-dashboard`, `07-moods` | Design shows budget rows; use them for Pos Dana bars. Add Kenyang and Disiplin meters, streak, reminders, `Beri makan Bubu`. |
| 2 Catat Transaksi | `10-record` | Add type, scope, `Darurat` flag, and the income split animation (Emas first). |
| 3 Riwayat Transaksi | `13-transactions`, `14-detail-transaction` | PRD wants inline category/scope edit and emergency toggle. |
| 4 Impor | `11-import`, `12-review` | Add import history and column mapping confirmation. |
| 5 Strategi Alokasi | `16-budget` (closest) | **No real design.** Build from bar rows, cards, chips. |
| 6 Pencatatan Alokasi | `24-reports` (closest) | **No real design.** Table + bar rows. |
| 7 Rencana Keuangan | `17-plans`, `18-new-plan` | |
| 8 Detail Rencana | `19-plan-detail`, `20-simulation` | Progress ring = `.donut`, line chart = `.mini-chart`. |
| 9 Pendapatan | `26-calendar` (closest) | **No real design.** List of reminders with due/overdue pills. |
| 10 Pengaturan | `28-profile`, `29-ai-settings`, `30-storage` | Settings rows. Add mood thresholds and mascot pack. |
| 11 Onboarding | `05-welcome`, `04-setup` | Add the three 3 Warna Uang cards and the split step. |
| 12 Tips Keuangan | none | **No design.** Three large cards in the same language. |
| Kategori & Aturan (part of 10 Pengaturan, own route `/kategori`) | none | **No design.** Added for review finding Phase 6 M3: a rules table (`.table-wrap`) with an add form, and the categories as indented rows with a Pos Dana select. Same cards, tabs, pills, and callouts as Pengaturan. |
| Paket Karakter (part of 10 Pengaturan, own route `/karakter`) | `31-addons` (pack picker only) | **No real design.** Added at the owner's request: the installed packs as settings rows, and the sixteen character slots of one pack as framed previews with status pills. Same cards, pills, and callouts as Pengaturan. |
| Add-on (beyond the PRD, own route `/addon`) | `31-addons` (card grid, eyebrow, callout) | Added at the owner's request. A catalog read from `content/addons.json`: cards in `.grid-3` under four section titles (Karakter, Data, Produk keuangan, Konsultasi), each with a 58px icon tile (the `avatar` slot for the character card), a status pill (green Tersedia, blue Tautan luar, gray Segera hadir), and at most one button. One gold callout on Produk keuangan. The design's "Pasang dari GitHub" buttons and its parser and template cards are not built: a card that is not available has no button. |

### Design screens not in the PRD (do not build)

`01-landing`, `02-login`, `03-register` (login is a PRD non-goal), `08-house`,
`09-rewards`, `15-wallets`, `21-emergency`, `22-chat`, `23-ai-review`,
`25-trends`, `27-insights`, `32-security`. The app opens straight
on Beranda (or Onboarding on first run). The sidebar lists the PRD screens and the
two pages the owner asked for (Paket Karakter, Add-on).

### Conflicts (PRD wins, logged in ASSUMPTIONS.md)

- Design has login/register and "brankas"; PRD has no login.
- Design "Dompet" (Pribadi/Keluarga/Bisnis wallets) is the PRD's `scope`, a filter, not a wallet.
- Design "Pos Anggaran" has six budget rows; PRD uses Pos Dana from the allocation strategy (3 Warna Uang).
- Design has six mood images; PRD has three moods (senang, sedih, marah). See the mood table.
- Design has AI chat and insights; PRD has AI only for categorization.

## Color palette

CSS custom properties from `:root` in `assets/style.css`:

| Token | Light | Dark (`body.dark`) | Use |
|---|---|---|---|
| `--bg` | `#f6f7f3` | `#172820` | Page background |
| `--surface` | `#fffefa` | `#20372b` | Cards, sidebar |
| `--paper` | `#ffffff` | `#20372b` | Inputs, table cells |
| `--ink` | `#20372e` | `#e6efe7` | Body text |
| `--dark` | `#173a2d` | | Dark green: import button, active tab |
| `--green` | `#2f7455` | | Brand green |
| `--mint` | `#d8eee1` | | Soft green fill |
| `--sage` | `#eaf2e9` | | Soft green fill |
| `--gold` | `#e7b54e` | | Accent, focus ring |
| `--yellow` | `#fff0c5` | | Gold tint |
| `--coral` | `#da7b70` | | Warning / expense |
| `--rose` | `#fff0ec` | | Coral tint |
| `--blue` | `#e5f1f7` | | Info tint |
| `--line` | `#e5eae3` | `#405445` | Borders |
| `--muted` | `#758179` | `#acbbaf` | Secondary text |

Other recurring values: primary button `#246a49` (hover `#174e35`), gold button
`#f4c55b`, danger button `#c96f66`, positive amount `#288356`, negative amount
`#ce766c`, progress fill `#4b9f70` (gold `#dfb14f`, coral `#df8b82`, blue `#79afc4`),
wallet top borders: default `#7fb9cb`, pribadi `#dd8c82`, keluarga `#77ae90`.
Hero gradients: `linear-gradient(105deg,#e8f1e4,#fffaf1 77%)`, plus coral, blue
and gold variants.

## Typography

- Family: `'Plus Jakarta Sans','DM Sans',system-ui,sans-serif`. The prototype loads
  it from Google Fonts; the app must bundle the font locally or fall back to the
  system font (no network at runtime).
- Base: 13px, line-height 1.6. The scale is small and dense.
- Page `h1`: `clamp(25px,2.7vw,36px)`, weight 800, letter-spacing -1.4px.
- Card `h2` 21px, `h3` 16px, `h4` 12px. Section title 15px/800.
- Metric: `clamp(22px,2.3vw,31px)`/800; small metric 20px/800.
- Eyebrow: 10px/800 uppercase, letter-spacing .12em, color `#6d977c`.
- Labels, tags, buttons: 10 to 11px, weight 750 to 800.
- Rupiah format: `Rp1.250.000` (`id-ID`, no space, no decimals); signed amounts
  as `+Rp…` / `-Rp…`.

## Spacing, radius, elevation

- Radius: cards 20px (`--radius`), hero 23px, login shell 24px, callout/bubble 16px,
  buttons and nav links 12px, inputs 11px, tabs 10px, pills/chips/progress 999px.
  Mobile cards drop to 16px.
- Card padding 22px (17px ≤800px, 15px ≤520px). Grid gap 17px.
- Border: 1px `--line` on every surface. Shadow: `0 15px 42px rgba(28,63,46,.065)`.
- Focus ring: `3px solid #e7b54e`, offset 2px.
- Sidebar 245px fixed (225px ≤1150px). Main content max ~1600px.
- Breakpoints: 1150px (4-col grids become 2-col), 800px (sidebar hidden, mobile top
  bar and 66px bottom nav with a raised round Bubu avatar in the center),
  520px (single column).

## Reusable components

Class names are from `style.css`; rebuild each as a React + Tailwind component.

| Component | Prototype class | Notes |
|---|---|---|
| App shell | `.app`, `.sidebar`, `.main`, `.topbar`, `.mobile-top`, `.bottom-nav` | Sidebar with grouped nav, dark "Impor" CTA, Bubu footer card |
| Brand | `.brand` | Logo mark 38px + wordmark, tagline "AI Personal Finance" |
| Page heading | `.page-heading`, `.eyebrow`, `.sub` | Eyebrow, h1, subtitle, optional CTA on the right |
| Card | `.card` | Base surface |
| KPI card | `.kpi`, `.kpi-icon`, `.metric` | Icon tile + big number + muted label |
| Hero | `.hero` (+ `.coral`, `.blue`, `.gold`, `.compact`) | Two columns: copy + Bubu image (`mix-blend-mode:multiply`) |
| Speech bubble | `.bubble` | Bubu's line of copy |
| Button | `.btn` + `primary`, `gold`, `outline`, `ghost`, `danger`, `sm`, `full` | |
| Pill / tag | `.pill`, `.tag` + `rose`, `gold`, `blue`, `gray` | |
| Chip | `.chip`, `.chip.active` | Filters, category pickers |
| Tabs | `.tabs`, `.tab` | Active tab is dark green |
| Field | `.field`, `.input`, `.input-lg` | Label above input; large amount input 25px/800 |
| Progress bar | `.progress` (+ `gold`, `coral`, `blue`) | 8px tall |
| Budget row | `.bar-row` | Name, bar, value |
| Donut | `.donut` | Conic-gradient ring with percent |
| Table | `.table-wrap`, `table` | Transactions; `.positive` / `.negative` amounts |
| Wallet card | `.wallet` (+ `pribadi`, `keluarga`) | Colored 4px top border |
| Plan card | `.plan` | Emoji, saved/goal, progress |
| Callout | `.callout` (+ `gold`, `rose`, `blue`), `.danger-band` | |
| Stepper | `.steps`, `.step.done`, `.wizard` | Onboarding and wizards |
| Drop zone | `.drop`, `.drop.drag` | Import screen |
| Empty state | `.empty-state` | Bubu santai + message + CTA |
| Chat | `.chat-messages`, `.message`, `.message.user`, `.chat-input` | |
| Calendar | `.calendar`, `.cal-day` | 7-column month grid |
| Line chart | `.mini-chart` | SVG, planned (dashed gold) vs actual (green) |
| Milestone list | `.milestone` | Numbered rows |
| Settings row | `.settings-row`, `.switch` | |
| Toast | `.toast` | Bottom-right, dark green |
| Auth layout | `.login-wrap`, `.login-art`, `.login-form` | Split art / form |

## Bubu artwork

Bubu is a soft, realistic grey tabby with a teal collar, a gold book charm, and a
green ledger. All files are WebP on a cream background and are drawn with
`mix-blend-mode:multiply` on light surfaces.

| File | Mood in design | Used for |
|---|---|---|
| `bubu-senang.webp` | Senang (happy) | Default mood, dashboard hero |
| `bubu-santai.webp` | Santai (relaxed) | Empty states |
| `bubu-lapar.webp` | Lapar (hungry) | No recent record |
| `bubu-waspada.webp` | Waspada (alert) | Budget warnings |
| `bubu-peduli.webp` | Peduli (caring) | Supportive messages |
| `bubu-marah.webp` | Marah (angry) | Long gap without a record |
| `bubu-hero.webp` | | Landing / large hero |
| `bubu-avatar.webp` | | Sidebar footer, mobile bottom-nav center, chat |
| `bububook-logo.webp` | | Brand mark |

Use these for the mascot pack instead of placeholder SVGs (overrides the blank
item 6 in `DECISIONS.md`).

**Mood mapping:** the PRD has three moods. `senang` uses `bubu-senang.webp`,
`marah` uses `bubu-marah.webp`, and `sedih` uses `bubu-lapar.webp` (there is no
*sedih* artwork; *lapar* fills that slot in the design). Optional extra assets in
the pack: `peduli` for the supportive `Darurat` message, `waspada` for an
overspent Pos Dana, `santai` for empty states, `hero` and `avatar`.

**Pos Dana colors (no design):** Merah `#da7b70` (coral), Biru `#79afc4`,
Hijau `#4b9f70`, Emas `#e7b54e`, taken from the palette above.

## Adapting to the stack

- Move the tokens above into the Tailwind theme (colors, radius, shadow, font).
- Rebuild screens as React components; do not copy `app.js` template strings.
- Replace emoji nav icons only if the PRD asks; the design uses emoji throughout.
- Dark theme is a `body.dark` class with overridden tokens.
- Demo data in `app.js` (transactions, plans, budget) is sample content, not a
  data model.
