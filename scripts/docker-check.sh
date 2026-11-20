#!/usr/bin/env bash
# Phase 7 acceptance check: builds the image, starts it, and proves that the app
# answers on its port and that data survives a restart of the container.
#
# It uses its own Compose project ("bububook-check"), its own volume, its own image
# tag ("bububook-check:local"), and port 18787, so a running BubuBook, its image, and
# its data are never touched. The containers, the volume, and the image it creates are
# removed at the end (Docker's build cache stays). Needs a running Docker daemon and network access for the build.
#
# Usage: bash scripts/docker-check.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PROJECT="bububook-check"
export BUBU_PORT=18787
# Not the tag of a real install (bububook:local): see `image` in docker-compose.yml.
export BUBU_IMAGE="bububook-check:local"
export BUBU_AI_PROVIDER=none
BASE="http://127.0.0.1:${BUBU_PORT}"
compose() { docker compose -p "$PROJECT" "$@"; }

if ! docker info >/dev/null 2>&1; then
  echo "docker-check: the Docker daemon is not reachable. Start Docker and run this again." >&2
  exit 2
fi

cleanup() {
  # `--rmi all`, not `local`: `local` skips an image that has a tag from the `image`
  # field. The only image of this project is the BUBU_IMAGE tag set above.
  compose down --volumes --remove-orphans --rmi all >/dev/null 2>&1 || true
}
trap cleanup EXIT

wait_for_health() {
  for _ in $(seq 1 60); do
    if curl -fsS "$BASE/api/health" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  echo "docker-check: the app did not answer on $BASE/api/health" >&2
  compose logs --tail 50 >&2 || true
  return 1
}

# The whole answer is read before it is searched, so a pipe never closes early.
expect() {
  local body
  body="$(curl -fsS "$1")"
  if ! grep -qF -- "$2" <<<"$body"; then
    echo "docker-check: $1 does not contain $2" >&2
    return 1
  fi
}

echo "==> build and start"
compose up -d --build
wait_for_health

echo "==> health endpoint"
expect "$BASE/api/health" '"status":"ok"'
expect "$BASE/api/health" '"frontend_built":true'

echo "==> frontend"
expect "$BASE/" '<!doctype html'

echo "==> runs as a normal user, published on this machine only"
test "$(compose exec -T bububook id -u)" != "0"
compose port bububook 8787 | grep -q '^127\.0\.0\.1:'

echo "==> mascot pack and links file are in the image"
expect "$BASE/api/mascots" '"id":"bubu"'
curl -fsS "$BASE/api/tips/links" >/dev/null

echo "==> create a record"
curl -fsS -X POST "$BASE/api/accounts" -H "Content-Type: application/json" \
  -d '{"name":"Akun uji Docker","type":"cash","institution":null}' >/dev/null

echo "==> backup download"
backup_file="$(mktemp)"
curl -fsS -o "$backup_file" "$BASE/api/backup"
head -c 15 "$backup_file" | grep -q 'SQLite format 3'
rm -f "$backup_file"

echo "==> recreate the container, keep the volume"
compose down
compose up -d
wait_for_health
expect "$BASE/api/accounts" '"name":"Akun uji Docker"'

echo "==> container healthcheck"
status=""
for _ in $(seq 1 45); do
  status="$(docker inspect --format '{{.State.Health.Status}}' "$(compose ps -q bububook)")"
  if [ "$status" = "healthy" ]; then
    break
  fi
  sleep 2
done
test "$status" = "healthy"

echo
echo "DOCKER CHECK OK: the app works on its port and the data persisted in the volume"
