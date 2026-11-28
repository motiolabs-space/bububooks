# BubuBook MVP: Build Spec for Claude Code

> How to use: put this file in the root of the `bububook` repo, open Claude Code there, then say:
> "Read BUBUBOOK_BUILD.md. Execute Phase 0 only, then stop and report."
> Continue one phase at a time. Do not skip the acceptance checks.
> Product behavior is defined in `PRD.md` (same folder). Read it first. If this file and the PRD conflict on behavior, the PRD wins.

## 1. Product summary

BubuBook ("AI Personal Finance") is an open source personal finance app that a user installs on their own laptop or their own VPS. The user drops transaction reports (bank statements, credit card statements, Gojek, Shopee, Tokopedia exports) into a folder. The app reads them, categorizes spending, tracks budgets and life plans, and a cat mascot named Bubu reacts to how well the user sticks to the plan.

- Repo: `motiolabs-space/bububooks`
- Co-created with Coach Ferra Trisiana; her 3 Warna Uang method is the default allocation strategy.
- Tone: cheerful, colorful, funny. Bubu is a chubby gray cat with a white belly.
- UI language: Bahasa Indonesia. Code, comments, commits, and docs for contributors: English.
- Currency: IDR, stored as integer rupiah (no decimals). Keep a `currency` column for the future.

## 2. Non-negotiable principles

1. **Local first.** Everything runs on localhost with zero required external services. Allowed outbound traffic: the optional AI provider, and links the user opens themselves. The app must be fully usable with no AI key at all (rules-based mode).
2. **User data stays with the user.** Never log raw statement contents. Never commit anything from `data/` or `samples/`.
3. **Minimal data to AI.** Only send date, amount, and description text to the AI provider. Mask account and card numbers (keep last 4 digits) before any AI call.
4. **Never invent statement formats.** Build source-specific parsers only from real sample files found in `samples/`. If no sample exists for a source, do not write that parser; rely on the generic importer instead.
5. **SQLite now, PostgreSQL later.** Use only SQLAlchemy features that work on both. No raw SQLite-specific SQL.
6. **Small, reviewable steps.** One phase per session, tests included, conventional commits.

## 3. Stack

| Layer | Choice |
|---|---|
| Language | Python 3.12 |
| Backend | FastAPI, Uvicorn, Pydantic v2, pydantic-settings |
| ORM and migrations | SQLAlchemy 2.x, Alembic |
| Database | SQLite (file at `data/bububook.db`) |
| Parsing | pdfplumber (PDF text), pandas + openpyxl (CSV, XLSX) |
| Folder watch | watchdog |
| AI | Provider interface with `anthropic`, `ollama`, and `none` implementations |
| Frontend | React + Vite + TypeScript + Tailwind CSS, Recharts for charts |
| CLI | Typer (`bububook start`, `bububook import`, `bububook doctor`) |
| Tests | pytest, httpx test client, Vitest for frontend |
| Lint | ruff, mypy (backend); eslint, prettier (frontend) |
| Packaging | `pyproject.toml` (uv), Dockerfile, docker-compose.yml |

In production mode FastAPI serves the built frontend as static files, so the user runs one process and opens `http://localhost:8787`.

## 4. Repository layout

```
bububook/
  backend/
    bububook/
      api/            # FastAPI routers
      core/           # settings, db session, logging
      models/         # SQLAlchemy models
      schemas/        # Pydantic schemas
      services/       # import, categorize, allocation, plans, mood
      parsers/        # base.py, generic_csv.py, pdf_text.py, plugins/
      ai/             # base.py, anthropic_provider.py, ollama_provider.py, none_provider.py
      cli.py
    alembic/
    tests/
  frontend/
    src/
      pages/  components/  mascot/  api/  i18n/
  mascots/
    bubu/             # manifest.json + mood assets (placeholder SVGs for now)
  content/
    links.json        # Tips Keuangan channel shortcuts (see 7.6)
  data/               # gitignored: db, inbox/, processed/, failed/
  samples/            # gitignored: real statements supplied by the owner
  docs/
  PRD.md
  BUBUBOOK_BUILD.md
  CLAUDE.md           # create in Phase 0: short conventions + commands
  README.md
  docker-compose.yml
```

## 5. Configuration (`.env`)

```
BUBU_DATA_DIR=./data
BUBU_PORT=8787
BUBU_TIPS_BASE_URL=             # reserved for the later bububook.id article service
BUBU_AI_PROVIDER=none          # none | anthropic | ollama
BUBU_AI_MODEL=                 # set by user; do not hard-code a model name
ANTHROPIC_API_KEY=
OLLAMA_BASE_URL=http://localhost:11434
```

When wiring the Anthropic provider, look up the current model IDs in the official Anthropic docs instead of guessing, and keep the model fully configurable.

## 6. Data model

All tables have `id`, `created_at`, `updated_at`.

- **accounts**: name, type (`bank`, `credit_card`, `ewallet`, `marketplace`, `cash`), institution, masked_number, currency
- **import_files**: filename, sha256 (unique), source_type, status (`pending`, `processed`, `failed`), error, row_count
- **transactions**: account_id, import_file_id, date, type (`pemasukan`, `pengeluaran`, `setoran`, `transfer`), fund_id (nullable), life_plan_id (nullable), amount (integer, negative = expense), description, merchant, category_id, scope (`bisnis`, `pribadi`, `keluarga`), is_emergency (bool), categorized_by (`rule`, `ai`, `user`), confidence, dedup_hash (unique)
- **categories**: name, parent_id (two levels), kind (`expense`, `income`, `transfer`), fund_key (which fund an expense in this category draws from), icon, color
- **rules**: pattern (substring or regex on description), category_id, scope, priority
- **allocation_strategies**: name, template_key, effective_from (first day of a month), is_active. A new row is created on every change so history is never rewritten.
- **funds** (Pos Dana): strategy_id, key (stable across strategy versions), name, percent (integer basis points, 6000 = 60%), color, icon, sort_order, carry_over (bool, default true). Percents of one strategy must total exactly 10000.
- **income_allocations**: transaction_id (the income), fund_key, amount, is_override (bool). One row per fund per income.
- **daily_checkins**: date (unique), kind (`recorded`, `no_transaction_today`)
- **life_plans**: name (e.g. kuliah, menikah, jalan-jalan), target_amount, target_date, saved_amount, priority, status, fund_key (source fund)
- **income_reminders**: name, kind (`main`, `second_income`), cadence (`daily`, `weekly`, `monthly`, `yearly`), expected_amount, next_due
- **mood_snapshots**: date, mood (`senang`, `sedih`, `marah`), kenyang (0 to 100), disiplin (0 to 100), streak, reasons (JSON)
- **settings**: key, value

`dedup_hash` = sha256 of account_id + date + amount + normalized description. Importing the same file or overlapping periods must never create duplicates.

## 7. Core behaviors

### 7.1 Import pipeline
1. Watch `data/inbox/`. Also allow upload from the UI and `bububook import <path>`.
2. Hash the file. Skip if already imported.
3. Detect the parser: plugin match first, then generic CSV/XLSX, then PDF text.
4. Generic CSV/XLSX: auto-detect date, amount (single column or debit/credit pair), and description columns; if detection confidence is low, store a pending mapping that the user confirms in the UI, and remember it per source.
5. PDF: extract text and tables with pdfplumber. If a plugin exists, use it. If not and AI is enabled, ask the AI to return transactions as strict JSON, validate with Pydantic, and mark the file as "needs review". If AI is off, mark the file as failed with a clear message.
6. Move the file to `processed/` or `failed/`.

Parser plugin contract (`parsers/base.py`):
```python
class StatementParser(Protocol):
    source_type: str
    def can_parse(self, path: Path, head_text: str) -> bool: ...
    def parse(self, path: Path) -> list[RawTransaction]: ...
```

### 7.2 Categorization
Order: user rules, then built-in keyword rules, then AI (batched, max 50 transactions per call, strict JSON output), then fallback `Lainnya`. A manual correction by the user offers to create a rule. Every transaction also gets a scope: `bisnis`, `pribadi`, or `keluarga`.

### 7.3 Allocation strategy, plans, reminders
- Seed on first run the default strategy `tiga_warna_uang` (3 Warna Uang by Coach Ferra Trisiana): `emas` (Uang Emas, 10%, sort first), `merah` (Uang Merah, 60%), `biru` (Uang Biru, 20%), `hijau` (Uang Hijau, 10%), with matching fund colors. Also ship templates `sederhana` (60 / 20 / 20), `kejar_tabungan` (50 / 40 / 10), and `lunasi_utang` (70 / 10 / 20). A strategy version stores `is_modified`; expose a reset to the original template.
- Every `pemasukan` is split into `income_allocations` using the strategy effective on the transaction date. Rounding remainder goes to the first fund. A per-income override is allowed and must still total the income amount.
- A `pengeluaran` draws from the fund mapped to its category. A `setoran` is recorded against its fund and optionally a life plan.
- Fund month view: allocated, used, remaining, percent used, with carry over from the previous month when `carry_over` is true. Balances may go negative.
- Users can edit percents, add, rename, or remove funds (2 to 8). Saving is rejected unless the total is exactly 100%. Saving creates a new strategy version with `effective_from`; earlier months keep their old version.
- Life plans: required monthly saving = (target_amount - saved_amount) / months remaining; show on-track or behind. Warn when the plans of one fund need more per month than that fund receives.
- Income reminders: surface due and overdue items on the dashboard, including second income targets.

### 7.4 Bubu mood engine (Tamagotchi)
Two meters, each 0 to 100, computed daily and on every new record:
- **Kenyang**: 100 when recorded today; decays with days since the last record or `no_transaction_today` check-in. Any new record refills it.
- **Disiplin**: starts at 100 for the month. Subtract for funds over allocation (proportional to overspend) and for missed plan contributions. Add for plan contributions made.
- **Transactions with `is_emergency = true` (accident, illness, and similar) are excluded from every penalty.** Bubu shows a supportive message instead.
- Mood (thresholds stored in settings, defaults below):
  - `marah`: no record for 7 days or more, or Disiplin below 40
  - `sedih`: no record for 3 to 6 days, or Disiplin 40 to 59
  - `senang`: otherwise
- Streak: consecutive days with a record or a `no_transaction_today` check-in.
- Bubu never dies and nothing is lost. Return mood, both meters, streak, and the top 3 reasons in Bahasa Indonesia, in a funny, warm voice. No shaming.

### 7.5 Mascot packs
`mascots/<name>/manifest.json` declares name, author, and an asset per mood plus optional message templates. The app loads the active pack from settings, so the community can publish replacement mascots as add-ons. Ship `bubu` with simple placeholder SVGs; real artwork will be dropped in later by the owner.

### 7.6 Tips Keuangan
- MVP scope is channel shortcuts only. No article content is bundled or stored locally.
- `content/links.json` holds the entries: `platform` (`instagram`, `tiktok`, `youtube`), `label`, `description`, `url`. Ship it with empty `url` values and a README; the owner fills in the real channel URLs. **Do not guess or invent the URLs or handles.** Entries with an empty URL are hidden.
- The frontend opens links in a new tab with `rel="noopener noreferrer"`. The backend never calls these platforms.
- Reserve, but do not build, the later article service: setting `BUBU_TIPS_BASE_URL` (default empty, intended `https://bububook.id`). When that phase comes, articles are fetched only from that host, only on user action, with no user data in the request, and saved under `data/tips/` when the user chooses to download.
- Never generate or rewrite content under Coach Ferra Trisiana's name.

## 8. API (prefix `/api`)

`GET /health`, `GET/POST /accounts`, `POST /imports` (upload), `GET /imports`, `POST /imports/{id}/mapping`, `GET /transactions` (filters: month, account, category, scope, search), `PATCH /transactions/{id}`, `GET/POST /categories`, `GET/POST/DELETE /rules`, `GET /strategies`, `GET /strategies/active`, `POST /strategies` (new version), `GET /strategy-templates`, `GET /funds/summary?month=YYYY-MM`, `GET /allocations?month=YYYY-MM`, `PUT /transactions/{id}/allocation` (override), `POST /checkins`, `GET/POST/PATCH /life-plans`, `GET/POST/PATCH /income-reminders`, `GET /dashboard?month=YYYY-MM`, `GET /mood`, `GET /tips/links`, `GET /mascots`, `PUT /settings`.

## 9. Frontend screens

1. **Beranda**: Bubu with mood and speech bubble, Kenyang and Disiplin meters, streak, month summary, fund progress bars, due reminders, button `Beri makan Bubu`.
2. **Transaksi**: table with filters, inline category and scope edit, emergency toggle.
3. **Impor**: drag and drop, import history, column mapping confirmation.
4. **Strategi Alokasi**: edit funds and percents, pick a template. **Pencatatan Alokasi**: ledger of each income split and each fund balance.
5. **Rencana Keuangan**: plan cards with progress and required monthly saving, plus a plan detail page with contribution checklist.
6. **Pendapatan**: income and second income reminders.
7. **Pengaturan**: AI provider, mascot pack, data folder, export and backup.
8. **Tips Keuangan**: shortcut cards to Coach Ferra Trisiana's Instagram, TikTok, and YouTube channels; offline note from Bubu.

Design: playful, rounded, colorful, mobile-friendly. All strings live in `frontend/src/i18n/id.ts`.

## 10. Phases and acceptance checks

**Phase 0: Scaffold.** Repo layout, tooling, `CLAUDE.md`, `.gitignore`, `.env.example`, health endpoint, empty frontend shell, CI workflow (lint + tests).
Check: `uv run pytest` passes, `bububook start` serves `/api/health` and the frontend shell.

**Phase 1: Data model.** Models, Alembic migration, seed categories, default strategy, and funds, CRUD for accounts and categories.
Check: migration runs on a fresh DB; tests cover seed and CRUD.

**Phase 2: Import pipeline.** Inbox watcher, upload endpoint, generic CSV/XLSX importer with mapping, PDF text path, dedup, file moves.
Check: importing the same fixture twice yields zero new rows; tests use synthetic fixtures only.

**Phase 3: Categorization.** Rules engine, AI provider interface with the three implementations, batching, user correction to rule.
Check: full test suite passes with `BUBU_AI_PROVIDER=none`; AI providers are tested with mocked responses.

**Phase 4: Allocation strategy, life plans, reminders.** Services, endpoints, dashboard aggregation.
Check: unit tests for income split and rounding, override, the 100% validation, the seeded 3 Warna Uang default, reset to original, tips links endpoint (empty URLs hidden), strategy versioning (changing the strategy leaves earlier months unchanged), fund month summary with carry over, and required-saving math.

**Phase 5: Mood engine and mascot packs.** Kenyang and Disiplin meters, streak, check-ins, emergency exclusion, pack loader, `bubu` placeholder pack with three moods.
Check: tests prove 7 days without records gives `marah`, one new record lifts the mood, and emergency transactions never lower Disiplin.

**Phase 6: Frontend.** All screens listed in the PRD wired to the API.
Check: `npm run build` succeeds and FastAPI serves the build; Vitest covers the mood component and the transaction table.

**Phase 7: Packaging and docs.** Dockerfile, docker-compose, README in Bahasa Indonesia (install on laptop, install on VPS, how to add a parser plugin, how to make a mascot pack), CONTRIBUTING in English.
Check: `docker compose up` gives a working app at port 8787 with data persisted in a volume.

## 11. Out of scope for the MVP

Multi-user and login, bank API connections, mobile apps, desktop installer, multi-currency, monetization features (referrals, ecourse, ebook), cloud sync.

## 12. Open decisions for the owner (ask before assuming)

1. License: MIT, Apache-2.0, or AGPL-3.0. Do not add a LICENSE file until confirmed.
2. Which statement sources to support first. The owner must place real sample files in `samples/` before any source-specific parser is written.
3. Final Bubu artwork and color palette.

## 13. Working rules for Claude Code

- Read this file and `CLAUDE.md` at the start of every session.
- Before coding a phase, post a short plan and the list of files to create or change.
- Write tests alongside the code. Run lint and tests before reporting a phase as done.
- If something in this spec is ambiguous or conflicts with reality, stop and ask instead of guessing.
- Never read, print, or commit the contents of `data/` or `samples/` beyond what a parser needs at runtime.
