#!/usr/bin/env bash
# Runs every lint and test command of the project. Exits non-zero on any failure.
# Needs no network and no Docker: dependencies must already be installed
# (.venv via `uv sync`, frontend/node_modules via `npm install`).
#
# Usage: bash scripts/verify.sh
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

if [ -d ".venv/Scripts" ]; then
  VENV_BIN="$ROOT/.venv/Scripts" # Windows (Git Bash)
elif [ -d ".venv/bin" ]; then
  VENV_BIN="$ROOT/.venv/bin" # Linux, macOS
else
  echo "verify: .venv not found. Create it and run 'uv sync' first." >&2
  exit 1
fi

if [ ! -d "frontend/node_modules" ]; then
  echo "verify: frontend/node_modules not found. Run 'npm install' in frontend/ first." >&2
  exit 1
fi

# Keep the developer's own configuration out of the test run.
unset BUBU_DATA_DIR BUBU_HOST BUBU_PORT BUBU_ALLOWED_HOSTS BUBU_TIPS_BASE_URL BUBU_AI_PROVIDER BUBU_AI_MODEL \
  BUBU_FRONTEND_DIST BUBU_CONTENT_DIR BUBU_MASCOTS_DIR BUBU_WATCH_INBOX ANTHROPIC_API_KEY OLLAMA_BASE_URL
export BUBU_AI_PROVIDER=none
export CI=1
export NO_COLOR=1

FAILED=()

step() {
  local name="$1"
  shift
  echo
  echo "==> $name"
  if "$@"; then
    echo "PASS: $name"
  else
    echo "FAIL: $name"
    FAILED+=("$name")
  fi
}

# Backend
step "backend: ruff check" "$VENV_BIN/ruff" check .
step "backend: ruff format --check" "$VENV_BIN/ruff" format --check .
step "backend: mypy" "$VENV_BIN/mypy"
step "backend: pytest" "$VENV_BIN/pytest"

# Frontend
cd "$ROOT/frontend" || exit 1
step "frontend: eslint" npm run --silent lint
step "frontend: prettier --check" npm run --silent format:check
step "frontend: typecheck" npm run --silent typecheck
step "frontend: vitest" npm run --silent test
step "frontend: build" npm run --silent build
cd "$ROOT" || exit 1

echo
if [ "${#FAILED[@]}" -gt 0 ]; then
  echo "VERIFY FAILED (${#FAILED[@]}):"
  for name in "${FAILED[@]}"; do
    echo "  - $name"
  done
  exit 1
fi
echo "VERIFY OK: all checks passed"
