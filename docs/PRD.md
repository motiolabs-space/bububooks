# BubuBook: Product Requirements Document (MVP)

Version 0.4, 18 November 2026. Companion to `BUBUBOOK_BUILD.md` (technical build spec). When the two conflict on product behavior, this PRD wins.

## 1. Overview

BubuBook ("AI Personal Finance") is an open source personal finance app that users install on their own laptop or their own VPS. It records money in and money out, splits every income into funds according to the user's own allocation strategy, tracks life plans, and uses a cat mascot named Bubu that behaves like a Tamagotchi pet: Bubu is happy when the user records regularly and follows the plan, sad when neglected, and angry when ignored for too long.

- Co-created with financial planner Coach Ferra Trisiana. Her "3 Warna Uang" method is the default way BubuBook manages money, and the Tips Keuangan menu points users to her content channels.
- Repo: `motiolabs-space/bububooks`
- UI language: Bahasa Indonesia. Currency: IDR, format `Rp1.250.000`.
- Tone: cheerful, colorful, funny, never shaming.

## 2. Goals and non-goals

**Goals**
1. Make daily finance recording a habit through the Bubu pet mechanic.
2. Give every rupiah of income a job through a simple allocation strategy.
3. Help users reach life plans (study, wedding, travel, emergency fund) with clear monthly targets.
4. Keep all data on the user's own machine.

**Non-goals for the MVP**
Multi-user and login, bank API connections, mobile native apps, multi-currency, monetization features, cloud sync.

## 3. Target users

| Persona | Need |
|---|---|
| Young worker with first salary | Simple rule for splitting salary, fun reason to keep recording |
| Family finance manager | Separate scope for pribadi, keluarga, bisnis; plans for school and holidays |
| Freelancer or small business owner | Irregular income, second income reminders, split business vs personal |

## 4. Core concepts

- **Transaksi**: one money movement. Types: `pemasukan`, `pengeluaran`, `setoran` (move money into a fund or plan), `transfer`.
- **Scope**: `pribadi`, `keluarga`, `bisnis`.
- **Pos Dana (fund)**: a named pocket that receives a percentage of every income.
- **Strategi Alokasi**: the set of Pos Dana and their percentages. Always totals 100%.
- **Rencana Keuangan (life plan)**: a goal with target amount and target date, funded from one Pos Dana.
- **Bubu**: the mascot whose condition reflects recording habit and plan discipline.

## 5. Features

### F1. Record transactions
- Manual input: amount, type, category, scope, date, note, optional `Darurat` flag.
- Import from files dropped in a folder or uploaded: bank and credit card statements, Gojek, Shopee, Tokopedia exports (CSV, XLSX, PDF).
- Auto categorization by rules, then AI if enabled. User corrections can become rules.
- No duplicates when the same file or overlapping period is imported again.

Acceptance: a user can record an expense in under 10 seconds from the dashboard; importing the same file twice adds zero rows.

### F2. Allocation strategy (Strategi Alokasi)

**Default strategy: 3 Warna Uang (Coach Ferra Trisiana)**

| Pos Dana | Color | Default | Purpose |
|---|---|---|---|
| Uang Merah | Red | 60% | Daily living and comfort: food, clothing, transport, bills, installments |
| Uang Biru | Blue | 20% | The future: investment, deposits, pension, education |
| Uang Hijau | Green | 10% | Safety: emergency fund and insurance |
| Uang Emas | Gold | 10% | Giving: zakat, infaq, sedekah. Set aside first, before the other funds |

The method is implemented as designed by Coach Ferra, and it is what a new user gets unless they choose otherwise. Every user may still modify it. A strategy that has been changed is labeled "Dimodifikasi" so it is clear it is no longer the original method, and one tap on "Kembalikan ke 3 Warna Uang" restores the original.

**Rules**
1. Every `pemasukan` is split automatically across the Pos Dana of the active strategy. Example: income Rp10.000.000 becomes Merah Rp6.000.000, Biru Rp2.000.000, Hijau Rp1.000.000, Emas Rp1.000.000. Emas is shown first in the split animation. Rounding remainder goes to the first Pos Dana.
2. The user may override the split for a single income (for example a bonus sent 100% to Simpanan).
3. Each expense category is mapped to one Pos Dana, so every `pengeluaran` reduces the balance of its Pos Dana. `setoran` to a deposit, investment, or plan is recorded against its Pos Dana.
4. Per Pos Dana and per month the app shows: allocated, used, remaining, and percentage used.
5. A Pos Dana may go negative. It is shown in coral with a Bubu comment, and it lowers the discipline score unless the transactions are flagged `Darurat`.
6. Unused balance at month end carries over to the next month by default. The user can switch a Pos Dana to "reset monthly".

**Customization per user**
1. Edit percentages freely; the app blocks saving unless the total is exactly 100%.
2. Add, rename, recolor, or remove Pos Dana (minimum 2, maximum 8).
3. Choose a ready template during onboarding based on the user's financial goal, then adjust:

| Template | Split |
|---|---|
| 3 Warna Uang (default) | 60 / 20 / 10 / 10: Merah, Biru, Hijau, Emas |
| Sederhana | 60 / 20 / 20: Harian dan Kewajiban, Simpanan dan Investasi, Dana Lain |
| Kejar Tabungan | 50 / 40 / 10 |
| Lunasi Utang | 70 / 10 / 20, with debt payments inside the daily fund |
| Bebas (custom) | User defines everything |

4. A strategy change takes effect from a chosen month. Earlier months keep the strategy they were recorded with, so history never changes.
5. Other methods that Coach Ferra uses often can be added later as extra templates, each with her explanation.
6. If AI is enabled, Bubu may suggest a strategy adjustment after 3 months of data. It is only a suggestion; the user decides.

Acceptance: percentages that do not total 100% cannot be saved; changing the strategy in March leaves January and February reports unchanged; a single income can be given a custom split.

### F3. Allocation ledger (Pencatatan Alokasi)
- A dedicated page lists each income with its split, and each Pos Dana with its running balance.
- Monthly view: planned percentage vs actual percentage of spending per Pos Dana.
- Export to CSV.

### F4. Financial plans (Rencana Keuangan)
- Create plans such as Kuliah S2, Menikah, Liburan, Dana Darurat: target amount, target date, priority, source Pos Dana.
- Required saving per month = (target minus saved) divided by months remaining.
- Status badge: `Sesuai rencana` or `Tertinggal`.
- Plan detail: progress ring, planned vs actual line, monthly checklist of contributions done and missed, button `Setor ke rencana ini`.
- Warning when the total required saving of all plans in one Pos Dana exceeds that Pos Dana's monthly allocation.

### F5. Income and second income reminders
- Expected incomes with cadence daily, weekly, monthly, yearly.
- Due and overdue items appear on the dashboard.

### F6. Bubu, the Tamagotchi mechanic

Two meters drive Bubu's mood.

| Meter | Goes up when | Goes down when |
|---|---|---|
| Kenyang (fullness) | The user records or imports transactions | Days pass without any record |
| Disiplin (discipline) | Pos Dana stay within allocation, plan contributions are made | A Pos Dana is overspent, plan contributions are missed |

| Mood | Condition (defaults, configurable in settings) |
|---|---|
| Senang | Recorded today or yesterday, and Disiplin is 60 or above |
| Sedih | No record for 3 to 6 days, or Disiplin between 40 and 59 |
| Marah | No record for 7 days or more, or Disiplin below 40 |

Rules
1. Recording a transaction ("Beri makan Bubu") raises Kenyang immediately and shows Bubu eating.
2. Daily streak counter; it resets to 0 after a day with no record. A day explicitly marked "tidak ada transaksi hari ini" keeps the streak.
3. Transactions flagged `Darurat` (accident, illness, and similar) never lower Disiplin. Bubu shows a supportive message instead.
4. Bubu never dies and nothing is lost. Recovery is always one record away.
5. Milestone celebrations at plan progress 25%, 50%, 75%, 100%.
6. Mascot is replaceable through community mascot packs.

Acceptance: with no records for 7 days the dashboard shows the Marah state; adding one record moves Bubu at least to Sedih on the same screen refresh; emergency transactions never change Disiplin.

### F7. Dashboard
Bubu with speech bubble, Kenyang and Disiplin meters, streak, month summary (Pemasukan, Pengeluaran, Sisa), Pos Dana progress bars, plans at a glance, due reminders, primary button `Beri makan Bubu`.

### F8. Settings
Allocation strategy, mood thresholds, AI provider (none, Anthropic, Ollama), mascot pack, data folder, export and backup.

### F9. Tips Keuangan
Content is not bundled with the app and is not stored locally by default. The menu is a gateway to Coach Ferra's own channels.

- **Channel shortcuts (MVP)**: three large cards that open Coach Ferra Trisiana's Instagram, TikTok, and YouTube channel in the browser or the installed app. Each card shows the platform, her name, and a one-line description.
- **Contextual shortcut**: Bubu can point to the Tips Keuangan menu from the dashboard, for example when Uang Merah is overspent.
- **Articles from bububook.id (after MVP)**: if downloadable articles are offered, they come only from a free service on the bububook.id website. The app shows the list from that service when online, and the user chooses which article to download for offline reading. No account is needed and no personal or financial data is sent.
- The app, the developers, and the AI must never write or alter content under Coach Ferra's name.
- Offline behavior: the shortcut cards still appear, with a friendly note from Bubu that the links need internet.

Acceptance: with no internet the page still renders and nothing else in the app is affected; opening the menu sends no user data anywhere; channel links are configurable without a code change.

## 6. Screens

1. Beranda (dashboard, three mood states)
2. Catat Transaksi
3. Riwayat Transaksi
4. Impor
5. Strategi Alokasi (3 Warna Uang by default, edit Pos Dana and percentages, templates)
6. Pencatatan Alokasi (ledger per income and per Pos Dana)
7. Rencana Keuangan (list)
8. Detail Rencana
9. Pendapatan (income reminders)
10. Pengaturan
11. Onboarding (meet Bubu, short intro to 3 Warna Uang from Coach Ferra, keep or adjust the split)
12. Tips Keuangan (channel shortcuts; article list from bububook.id after MVP)

## 7. Key user flows

1. **Onboarding**: meet Bubu, learn 3 Warna Uang in three short cards, keep the default split or adjust it, add first account.
2. **Salary day**: record income, see the automatic split animation into Pos Dana, optionally override.
3. **Daily**: open app, tap `Beri makan Bubu`, record expense, see Pos Dana balance and Bubu reaction.
4. **Plan contribution**: open a plan, tap `Setor ke rencana ini`, amount is taken from its Pos Dana.
5. **Month end**: review planned vs actual per Pos Dana, accept or ignore Bubu's suggestion.

## 8. Non-functional requirements

- Runs fully offline on localhost; AI is optional. The only other outbound traffic is user-initiated: opening channel links, and later the optional article service on bububook.id.
- Only date, amount, and description are ever sent to an AI provider; account numbers are masked.
- Dashboard loads in under 1 second with 50.000 transactions on an ordinary laptop.
- One-command start; data in a single folder that is easy to back up.
- Responsive from 360px to desktop.

## 9. Success metrics (measured locally, opt-in sharing only)

- Recording habit: share of days with at least one record in the first 30 days.
- Average streak length.
- Share of users who keep every Pos Dana within allocation in a month.
- Share of plans with status `Sesuai rencana`.

## 10. Release scope

| Release | Content |
|---|---|
| MVP (0.1) | F1 manual input and generic import, F2 to F9 |
| 0.2 | Source-specific parsers, AI strategy suggestion, free article service on bububook.id with download for offline reading |
| Later | Desktop installer, mascot pack gallery, multi-user on VPS |

## 11. Open decisions

1. License: MIT, Apache-2.0, or AGPL-3.0.
2. Which other methods from Coach Ferra should become templates after the MVP.
3. Mood thresholds (3 and 7 days are starting assumptions).
4. First statement sources to support, with real sample files.
5. Final Bubu artwork for each mood.
6. Tips Keuangan: the exact Instagram, TikTok, and YouTube channel URLs of Coach Ferra, her photo and short bio, and for the later bububook.id article service: its API, hosting, and the license of the articles.
7. How Coach Ferra is credited in the app and in the README.
