# BubuBook Assumptions

One line per assumption. Append new ones at the end.

- The project folder was not a git repository, so the orchestrator ran `git init`; the default branch is `master`.
- Spec files are read from `docs/` instead of the repo root and are not moved.
- Design reference: the zip was extracted to `docs/design-reference/`; `app.js` inside it was read, never executed.
- License: none chosen, so no LICENSE file is added.
- Tips Keuangan: channel URLs are blank, so `content/links.json` ships with empty URLs and those cards stay hidden.
- Statement samples: none supplied, so only the generic CSV, XLSX, and PDF text importers are built.
- 3 Warna Uang: the 60 / 20 / 10 / 10 split is used as written in the PRD; Coach Ferra's confirmation is still blank.
- Mood thresholds: sedih at 3 days and marah at 7 days without a record, editable in settings.
- Mascot artwork: the Bubu WebP files from the design reference are used for the `bubu` pack instead of placeholder SVGs.
- Mood artwork: there is no "sedih" image, so `sedih` renders `bubu-lapar.webp`; `peduli`, `waspada`, `santai` are optional extras.
- Coach Ferra credit: one neutral line, "Metode 3 Warna Uang oleh Coach Ferra Trisiana"; no photo, bio, or quotes.
- Templates Kejar Tabungan and Lunasi Utang reuse the generic fund names of Sederhana, because the PRD gives only their percentages.
- Rounding remainder of an income split goes to the fund with the lowest `sort_order` (Emas in the default strategy).
- Amounts are stored as signed integer rupiah; the API takes a positive amount plus a type and applies the sign.
- Mood on day 2 without a record is still senang (build spec thresholds), although the PRD table says "today or yesterday".
- Endpoints missing from the build spec but needed by the PRD are added: create and delete transaction, plan contribution, read settings, CSV export, backup.
- Python: the machine has 3.14 and no uv; the project uses a local `.venv` with uv installed inside it, and `requires-python >=3.12`.
- Fonts: Plus Jakarta Sans is bundled with the frontend or falls back to system fonts; nothing is fetched from Google at runtime.
- Design screens that are not in the PRD (login, register, wallets, AI chat, insights, add-on gallery, security audit, and others) are not built.
- Pos Dana colors come from the design palette: Merah `#da7b70`, Biru `#79afc4`, Hijau `#4b9f70`, Emas `#e7b54e`.
- Phase 0: `pyproject.toml` and `uv.lock` live at the repo root (the Python package is `backend/bububook`), so `uv run pytest` works from the root.
- Phase 0: `uv` is listed in the dev dependency group so that `uv sync` keeps the copy installed inside `.venv` (no global uv on this machine).
- Phase 0: only the dependencies needed so far are installed (FastAPI, Uvicorn, Pydantic, pydantic-settings, Typer); SQLAlchemy, Alembic, pandas, pdfplumber, watchdog and the AI SDKs are added in the phase that first uses them.
- Phase 0: the server binds to `127.0.0.1` by default (local first); `BUBU_HOST` or `bububook start --host` changes it for VPS or Docker use.
- Phase 0: `BUBU_FRONTEND_DIST` (default `frontend/dist`) was added so the location of the built frontend can be overridden in tests and packaging.
- Phase 0: `bububook import` is not registered yet; it arrives with the import pipeline in Phase 2. `bububook start` and `bububook doctor` exist.
- Phase 0: `content/links.json` ships with the platform name as the card description, because no description text was supplied and none may be written under Coach Ferra Trisiana's name.
- Phase 0: frontend uses Tailwind CSS v4 (CSS-first `@theme` tokens, no `tailwind.config.js`) and bundles Plus Jakarta Sans through `@fontsource-variable/plus-jakarta-sans`.
- Phase 0: the CI workflow runs `scripts/verify.sh` on Python 3.12 and Node 22; it has not been executed, because nothing is pushed.
- Phase 0: `mascots/bubu/` is not created yet; the mascot pack is built in Phase 5.
