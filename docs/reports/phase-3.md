# Phase 3 report: Categorization

Branch `phase-3`. Scope: build spec section 10, Phase 3 ("Rules engine, AI provider
interface with the three implementations, batching, user correction to rule"), with the
behavior of build spec 7.2 and PRD F1 and section 8 (privacy). Backend only; the screens
arrive in Phase 6.

## What was built

**Categorization engine** (`backend/bububook/services/categorize.py`)

- Order from build spec 7.2: user rules, built-in keyword rules, AI in batches of at most
  50, then the fallback category (`Lainnya` for money out, `Pemasukan Lainnya` for money in).
- User rules: plain text (case and spacing ignored) or regular expression, tried by
  priority and then age; a rule may also set the scope.
- Built-in keywords (`services/keyword_rules.py`): generic Indonesian spending words and
  everyday merchant names, whole-word match, longest keyword wins. No statement format is
  described anywhere. They point at seeded categories by name and switch off when the
  user renames or deletes that category.
- A category must fit the direction of the money (expense, income, transfer). Rules,
  keywords, AI answers, and manual edits all follow it.
- `categorized_by` and `confidence` record the source. A row nothing matched has
  `categorized_by` empty, so a later run picks it up again. A category chosen by the user
  is never changed.
- Existing rows are covered: imports categorize their new rows; a one-time, rules-only
  backfill runs at app start for rows from Phase 2; `POST /api/categorize` and
  `bububook categorize [--all] [--no-ai]` run it on demand.
- 50.000 rows are categorized in about 1 second without AI (measured once by hand).

**AI providers** (`backend/bububook/ai/`)

- `AIProvider` contract with `categorize` and `extract_transactions`; three
  implementations: `none` (does nothing), `anthropic` (official SDK, Messages API),
  `ollama` (`/api/chat` over HTTP). `build_provider(settings)` picks one.
- No model name is hard-coded. `BUBU_AI_MODEL` empty with a provider selected stops
  `bububook start`, `import`, `categorize`, and the app with one clear message;
  `bububook doctor` reports it. Anthropic also needs `ANTHROPIC_API_KEY`.
- Strict JSON: the shape is asked for in the prompt and checked with strict Pydantic
  models; rows that name an unknown transaction or category, or a category of the wrong
  direction, are dropped one by one.
- Provider failures become `AIError` with a Bahasa Indonesia message and none of the
  provider's own text. In categorization the first failed call stops the AI step, the rest
  goes to the fallback, and the reason is returned in `ai_error`. An import never fails
  because categorization failed.

**Privacy** (`ai/privacy.py`, `ai/base.py`, `parsers/pdf_text.py`)

- A categorization call carries, per transaction: a number from 1 to 50, date, amount,
  and the description with every run of 8 or more digits masked to its last 4. Plus the
  list of category ids, names, and kinds to choose from. No database id, account, scope,
  or file name.
- PDF (open question from review M4, resolved PRD first): the AI never gets statement
  text. Only lines that hold a date and an amount are sent, numbers masked, without the
  lines about the holder, address, account, limits, totals, or balances, and without a
  trailing running balance when the arithmetic proves it is one. 50 lines per call.
  Limits of this filter are listed in `docs/ASSUMPTIONS.md`.
- Log lines carry counts and exception type names only.

**API**

- `GET /api/transactions` (filters `month`, `account`, `category`, `scope`, `search`;
  `limit`, `offset`; answer `{items, total, limit, offset}`), `GET /api/transactions/{id}`,
  `PATCH /api/transactions/{id}` (category, scope, emergency flag).
- User correction to rule: a `PATCH` that changes the category answers with
  `rule_suggestion` (pattern, category); posting it to `POST /api/rules` creates the rule
  and applies it to existing rows.
- `GET/POST /api/rules`, `DELETE /api/rules/{id}`, `POST /api/categorize`.

**Other**

- `scripts/verify.sh` already ran every backend and frontend check; no new command was
  needed. Tests now run under a guard that refuses any connection leaving this machine.
- Dependencies added: `anthropic` (2.10) and `httpx2` (the HTTP library the SDK and the
  Starlette test client use). `httpx` was removed from the dev group.
- `CLAUDE.md`, `.env.example`, and `docs/ASSUMPTIONS.md` are updated.

## Acceptance checks

| Check (build spec 10, Phase 3) | Result | Evidence |
|---|---|---|
| Full test suite passes with `BUBU_AI_PROVIDER=none` | PASS | `scripts/verify.sh` exports `BUBU_AI_PROVIDER=none`; 450 backend tests pass. `test_without_ai_everything_still_gets_a_category` and `test_the_default_app_has_the_none_provider` cover the rules-only mode. |
| AI providers are tested with mocked responses | PASS | `backend/tests/test_ai_providers.py`: Anthropic through the real SDK on `httpx2.MockTransport`, Ollama on the same mock transport; success, code-fenced answers, HTTP 400/401/403/404/429/500, connection errors, refusal, cut-off answer, broken JSON. No test opens a network connection (guard in `conftest.py`); no API key was used. |

Scope items of the phase:

| Item | Result | Evidence |
|---|---|---|
| Rules engine | PASS | `test_categorize.py`: order, priority, regex, rule scope, direction of money, keywords (21 cases), user rows untouched, pending vs all. |
| AI provider interface with the three implementations | PASS | `ai/base.py`, `none_provider.py`, `anthropic_provider.py`, `ollama_provider.py`; `test_ai_providers.py`. |
| Batching (max 50 per call, strict JSON) | PASS | `test_ai_gets_batches_of_at_most_fifty` (120 rows give calls of 50, 50, 20), `test_at_most_fifty_transactions_per_call`, the strict JSON cases. |
| User correction to rule | PASS | `test_a_correction_offers_a_rule_and_the_rule_reaches_existing_rows`, `test_rules_crud`. |
| Only date, amount, description to AI, numbers masked (PRD 8) | PASS | `test_anthropic_categorize_sends_only_date_amount_and_masked_description` reads the request body; `test_candidate_lines_keep_transaction_lines_only` for PDF. |
| No hard-coded model; empty model fails clearly | PASS | `test_no_model_name_is_hard_coded`, `test_a_provider_without_a_model_name_fails_with_a_clear_message`, `test_the_app_does_not_start_with_a_provider_but_no_model`, the CLI test for all four commands. |
| Rows that already exist are categorized | PASS | `test_backfill_runs_once_and_never_calls_ai`, `test_categorize_endpoint_uses_the_provider_of_the_app`, `test_categorize_command_reports_counts`. |

## Verify output (summary)

`bash scripts/verify.sh`: exit 0, `VERIFY OK: all checks passed`.

- backend: ruff check PASS, ruff format --check PASS, mypy PASS (strict, 74 files),
  pytest PASS (450 passed in about 66 s)
- frontend: eslint PASS, prettier PASS, typecheck PASS, vitest PASS (3 tests), build PASS

## Skipped or uncertain

- No real AI call was made: there is no API key and no Ollama on this machine, and tests
  may not use the network. The Anthropic request shape was checked against the installed
  SDK (2.10) and its documentation, and exercised through the SDK with a mock transport;
  the Ollama request follows its `/api/chat` contract and was not run against a real
  server. Prompt quality (how well a model categorizes) is untested.
- The Anthropic call sets no thinking, effort, sampling, structured-output, or fallback
  parameters, because the model is whatever the user names and those differ per model.
  A model that needs more than 16000 output tokens for 50 rows would report a cut-off
  answer, which is handled as an AI failure.
- The PDF line filter is best effort by design (see `docs/ASSUMPTIONS.md`): names inside
  a transaction description are sent; a transaction line that contains one of the dropped
  words is not imported; AI-read PDFs stay flagged `needs_review`.
- AI categorization runs inside the upload request. A large file with AI switched on
  keeps the request open (one call per 50 rows). A background job was left out as too
  much for this phase.
- A user regex is run as written; a pathological pattern could be slow. Single-user local
  app, so accepted.
- `POST /transactions` and `DELETE /transactions/{id}` (kickoff item 9) are left for
  Phase 4, where income allocation exists. Giving a row a transfer category does not
  change its type; Phase 4 has to decide how those rows count in allocation.
- AI provider and model are set through `.env` only; the settings screen and
  `PUT /settings` come later.
- Open review findings from phases 0 to 2 were not touched, except that review M4 of
  phase 2 (PDF text to AI) is resolved here.
- PostgreSQL was not run (none on this machine); the new queries use portable SQLAlchemy
  only (keyset paging, bulk update by primary key, `lower(...) LIKE` with an escape).
