# BubuBook Kickoff Notes

Spec files live in `docs/` (`PRD.md`, `BUBUBOOK_BUILD.md`, `DECISIONS.md`,
`PROMPTS.md`), not the repo root. The design reference is in
`docs/design-reference/` and is summarized in `docs/DESIGN_NOTES.md`.

## 1. Product summary

BubuBook is a self-hosted personal finance app for Indonesian users. It runs on
the user's own laptop or VPS as one local process, with no login and no required
outside service. The user records money in and out by hand or by importing
statement files. Every income is split automatically into "Pos Dana" funds by an
allocation strategy; the default is Coach Ferra Trisiana's 3 Warna Uang
(Merah 60, Biru 20, Hijau 10, Emas 10). Expenses draw from the fund their
category maps to. Life plans (wedding, study, travel, emergency fund) get a
required monthly saving and an on-track or behind badge. A cat mascot, Bubu,
works like a Tamagotchi: two meters (Kenyang for recording habit, Disiplin for
staying within funds and plans) decide whether Bubu is senang, sedih, or marah.
Bubu never dies and never shames. A Tips Keuangan page links out to Coach
Ferra's channels. AI is optional and only helps categorize. UI is Bahasa
Indonesia; money is integer rupiah shown as `Rp1.250.000`.

## 2. Ambiguities and contradictions, and how each is resolved

The PRD wins on behavior. The build spec wins on stack and data model. The
design reference wins on visuals only.

| # | Issue | Resolution |
|---|---|---|
| 1 | Build spec 1 describes the product as import-first with "budgets"; the PRD is record-first with Pos Dana. | Follow the PRD: manual record is the primary flow, "budget" means Pos Dana. |
| 2 | Build spec 13 says "stop and ask" and "post a plan first"; the run is unattended. | Never ask. Take the safest reversible default and log it in `docs/ASSUMPTIONS.md`. The plan goes in the phase report. |
| 3 | Build spec 7.5 and Phase 5 say placeholder SVGs; the design reference ships real Bubu artwork. | Use the WebP artwork from the design reference for the `bubu` pack (orchestrator rule). |
| 4 | PRD has three moods; the artwork has six images and no "sedih". | Behavior uses the three PRD moods. `sedih` renders `bubu-lapar.webp`. `peduli`, `waspada`, `santai` are optional extra pack assets. |
| 5 | PRD rule F2.1: "Rounding remainder goes to the first Pos Dana". Emas is sorted first. | The remainder goes to the fund with the lowest `sort_order`, which is Emas in the default strategy. |
| 6 | Sederhana, Kejar Tabungan, Lunasi Utang templates: the PRD names the funds only for Sederhana. | Sederhana uses the PRD names. The other two reuse generic names (Harian dan Kewajiban, Simpanan dan Investasi, Dana Lain) with their own percentages. No content is attributed to Coach Ferra. |
| 7 | PRD F2 says a Pos Dana can be set to "reset monthly"; the data model has `carry_over` (bool). | Same thing: `carry_over = false` means reset monthly. |
| 8 | PRD screens list 12; build spec 9 lists 8 and merges some. | Build all 12 PRD screens. Catat Transaksi and Onboarding are separate screens. |
| 9 | Build spec API has no `POST /transactions`, no `DELETE`, no plan contribution endpoint, no `GET /settings`, no export. | Add the minimum the PRD needs: `POST /transactions`, `DELETE /transactions/{id}`, `POST /life-plans/{id}/contributions`, `GET /settings`, CSV export for allocations and transactions, backup download. |
| 10 | Mood: PRD says Senang needs "recorded today or yesterday"; build spec says `senang` is "otherwise" (0 to 2 days). | Follow the build spec thresholds, which match the PRD's Sedih (3 to 6 days) and Marah (7 or more). Day 2 without a record is still senang. Thresholds are settings. |
| 11 | PRD acceptance: "adding one record moves Bubu at least to Sedih". Disiplin below 40 alone would keep Marah. | A new record refills Kenyang; mood is then decided by the worse of the two meters, but the "one record lifts" acceptance is tested for the no-record cause. Logged as an assumption. |
| 12 | Stack says Python 3.12 and uv. This machine has Python 3.14 and no uv, and global installs are forbidden. | `requires-python >=3.12`. Use a project-local `.venv` made with the installed Python, and install uv inside it with pip. `scripts/verify.sh` runs tools from `.venv`. |
| 13 | Design has login, register, wallets, AI chat, insights, add-on gallery, security audit. | Not in the PRD, so not built. See `docs/DESIGN_NOTES.md`. |
| 14 | Design "Dompet" (Pribadi, Keluarga, Bisnis) vs PRD scope. | Scope is a field and a filter on transactions, not a wallet. |
| 15 | Build spec stores amount as "negative = expense" and also has a `type`. | Store signed integer rupiah: `pengeluaran` and `setoran` negative, `pemasukan` positive, `transfer` either sign. The API accepts a positive amount plus type and applies the sign. |
| 16 | Dashboard must load under 1 second with 50.000 transactions. | Aggregate in SQL with indexes on date, type, fund; no per-row Python loops in the dashboard path. A test seeds 50.000 rows and checks the time with a generous margin. |
| 17 | Prototype loads fonts from Google Fonts; the app must work offline. | Bundle the font with the frontend (npm package) or fall back to system fonts. No runtime request to Google. |

## 3. Open decisions left blank in DECISIONS.md, and the default used

| # | Decision | Default |
|---|---|---|
| 1 | License | No LICENSE file is added. |
| 2 | Tips Keuangan channel URLs | `content/links.json` ships with empty URLs; cards with an empty URL are hidden and Bubu shows a "belum ada tautan" note. |
| 3 | Statement samples | None supplied. Only generic CSV, XLSX, and PDF text importers are built. No source-specific parser. |
| 4 | 3 Warna Uang confirmed by Coach Ferra | Left blank. The 60 / 20 / 10 / 10 split from the PRD is used as written. No explanatory text is written under her name. |
| 5 | Mood thresholds | Filled in: sedih at 3 days, marah at 7 days. Used as defaults, editable in settings. |
| 6 | Mascot artwork | Left blank, but the design reference includes artwork, so that is used instead of placeholder SVGs. |
| 7 | Other notes | None. |
| 8 | How Coach Ferra is credited (PRD open decision 7) | One neutral line: "Metode 3 Warna Uang oleh Coach Ferra Trisiana". No photo, no bio, no quotes. |
| 9 | Extra templates from Coach Ferra (PRD open decision 2) | None added. |
