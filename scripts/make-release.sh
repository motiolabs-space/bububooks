#!/usr/bin/env bash
# Builds the release package for people who install without Git and Node.js:
#
#   release/BubuBook-<version>.zip      (version from pyproject.toml)
#
# The zip holds one folder, BubuBook/, with the files the app needs at runtime, the
# built frontend, and the installer and launcher scripts. Tracked files are taken from
# the last commit with `git archive`, so nothing untracked or ignored (data/, samples/,
# .env, .venv) can get in; frontend/dist is then built and added.
#
# Needs Git, Node.js (frontend/node_modules is installed with `npm ci` when missing),
# and the project venv (its Python writes the zip).
#
# Usage: bash scripts/make-release.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# What goes into the package, next to frontend/dist. Paths from the repo root, one per
# line; backend/tests/test_packaging.py reads this list. Never data, samples, or docs.
RELEASE_PATHS=(
  "backend/bububook"
  "backend/alembic"
  "content"
  "mascots"
  "alembic.ini"
  "pyproject.toml"
  "uv.lock"
  ".env.example"
  "README.md"
  "BACA-DULU.txt"
  "Petunjuk-BubuBook.pdf"
  "Pasang BubuBook.bat"
  "Jalankan BubuBook.bat"
  "Hentikan BubuBook.bat"
  "pasang.sh"
  "jalankan.sh"
)

if [ -x ".venv/Scripts/python.exe" ]; then
  PYTHON="$ROOT/.venv/Scripts/python.exe" # Windows (Git Bash)
elif [ -x ".venv/bin/python" ]; then
  PYTHON="$ROOT/.venv/bin/python" # Linux, macOS
else
  echo "make-release: .venv not found. Create it and run 'uv sync' first." >&2
  exit 1
fi

# The package is cut from the last commit, the frontend from the working tree: they
# must be the same thing.
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "make-release: there are uncommitted changes. Commit or stash them first." >&2
  exit 1
fi

VERSION="$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml | head -n 1)"
if [ -z "$VERSION" ]; then
  echo "make-release: no version found in pyproject.toml." >&2
  exit 1
fi

OUT="$ROOT/release"
STAGE="$OUT/stage"
TOP="$STAGE/BubuBook"
ZIP="$OUT/BubuBook-$VERSION.zip"
rm -rf "$STAGE" "$ZIP"
mkdir -p "$TOP"

echo "==> frontend build"
(
  cd frontend
  if [ ! -d node_modules ]; then
    npm ci --no-audit --no-fund
  fi
  npm run --silent build
)
if [ ! -f frontend/dist/index.html ]; then
  echo "make-release: frontend/dist/index.html is missing after the build." >&2
  exit 1
fi

echo "==> tracked files of $(git rev-parse --short HEAD)"
git archive --format=tar HEAD -- "${RELEASE_PATHS[@]}" | tar -x -C "$TOP"
mkdir -p "$TOP/frontend"
cp -R frontend/dist "$TOP/frontend/dist"

# A last look at what was staged: user data, secrets, and development folders never ship.
LEAKS="$(
  cd "$TOP" && find . \( \
    -name data -o -name samples -o -name docs -o -name tests -o -name logs \
    -o -name .git -o -name .venv -o -name node_modules -o -name __pycache__ \
    -o -name '.env' -o -name '.env.*' -o -name '*.db' -o -name '*.log' \
    \) ! -name '.env.example' -print
)"
if [ -n "$LEAKS" ]; then
  echo "make-release: these must not be in a release:" >&2
  echo "$LEAKS" >&2
  exit 1
fi

echo "==> zip"
"$PYTHON" - "$STAGE" "$ZIP" <<'PY'
import sys
import zipfile
from pathlib import Path

stage, target = Path(sys.argv[1]), Path(sys.argv[2])
files = sorted(path for path in stage.rglob("*") if path.is_file())
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
    for path in files:
        info = zipfile.ZipInfo.from_file(path, path.relative_to(stage).as_posix())
        info.compress_type = zipfile.ZIP_DEFLATED
        # Shell scripts stay executable when the zip is unpacked on macOS or Linux.
        mode = 0o755 if path.suffix == ".sh" else 0o644
        info.external_attr = (0o100000 | mode) << 16
        archive.writestr(info, path.read_bytes(), compresslevel=9)
print(f"{len(files)} files, {target.stat().st_size / 1_000_000:.1f} MB")
PY
rm -rf "$STAGE"

echo "RELEASE OK: release/BubuBook-$VERSION.zip"
