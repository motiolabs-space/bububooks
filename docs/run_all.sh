#!/usr/bin/env bash
# BubuBook unattended build runner.
# Runs: kickoff, then for each phase: build -> verify -> review -> fix -> verify.
# Usage:   ./run_all.sh
# Resume:  START_PHASE=3 ./run_all.sh
# Options: END_PHASE=7 MAX_TURNS=200 SKIP_REVIEW=1 CLAUDE_BIN=claude
set -uo pipefail

START_PHASE="${START_PHASE:-0}"
END_PHASE="${END_PHASE:-7}"
MAX_TURNS="${MAX_TURNS:-200}"
SKIP_REVIEW="${SKIP_REVIEW:-0}"
CLAUDE_BIN="${CLAUDE_BIN:-claude}"
LOG_DIR="logs/run-$(date +%Y%m%d-%H%M%S)"

say()  { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*" | tee -a "$LOG_DIR/runner.log"; }
stop() { say "STOPPED: $*"; say "Resume with: START_PHASE=${CURRENT_PHASE:-$START_PHASE} ./run_all.sh"; exit 1; }

# --- preflight -------------------------------------------------------------
command -v git >/dev/null || { echo "git not found"; exit 1; }
command -v "$CLAUDE_BIN" >/dev/null || { echo "Claude Code CLI ('$CLAUDE_BIN') not found"; exit 1; }
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || { echo "Run this inside the bububook git repo"; exit 1; }
cd "$(git rev-parse --show-toplevel)" || exit 1
for f in PRD.md BUBUBOOK_BUILD.md PROMPTS.md DECISIONS.md; do
  [ -f "$f" ] || { echo "Missing $f in repo root"; exit 1; }
done
git config user.name >/dev/null && git config user.email >/dev/null \
  || { echo "Set git user.name and user.email first"; exit 1; }

mkdir -p "$LOG_DIR"
for entry in "data/" "samples/" "logs/"; do
  grep -qxF "$entry" .gitignore 2>/dev/null || echo "$entry" >> .gitignore
done

# --- helpers ---------------------------------------------------------------
extract() {  # extract <block-name> from PROMPTS.md
  awk -v b="<!-- BEGIN $1 -->" -v e="<!-- END $1 -->" \
    '$0==e{f=0} f{print} $0==b{f=1}' PROMPTS.md
}

snapshot() {  # commit anything left uncommitted
  git add -A
  git diff --cached --quiet || git commit -q -m "$1"
}

run_claude() {  # run_claude <label> <prompt>
  local label="$1" prompt="$2" log="$LOG_DIR/$1.log"
  [ -n "$prompt" ] || stop "empty prompt for $label (are the markers in PROMPTS.md intact?)"
  say "start  $label"
  "$CLAUDE_BIN" -p "$prompt" \
    --permission-mode acceptEdits \
    --allowedTools "Read,Edit,Write,Glob,Grep,Bash" \
    --disallowedTools "Bash(git push:*)" \
    --max-turns "$MAX_TURNS" >"$log" 2>&1
  local rc=$?
  [ $rc -eq 0 ] || stop "$label exited with code $rc. See $log (usage limit, turn limit, or an error)."
  say "done   $label"
}

verify() {  # verify <label>; returns 0 on pass
  [ -f scripts/verify.sh ] || { say "no scripts/verify.sh yet"; return 1; }
  bash scripts/verify.sh >"$LOG_DIR/$1.log" 2>&1
}

gate() {  # gate <phase> <stage>: verify, one repair attempt, else stop
  local n="$1" stage="$2"
  if verify "phase-$n-verify-$stage"; then say "verify passed ($stage)"; return 0; fi
  say "verify failed ($stage), one repair attempt"
  local tail_log prompt
  tail_log="$(tail -n 80 "$LOG_DIR/phase-$n-verify-$stage.log" 2>/dev/null || echo 'scripts/verify.sh is missing')"
  prompt="$(extract repair)"
  prompt="${prompt//\{\{N\}\}/$n}"
  prompt="${prompt//\{\{VERIFY_LOG\}\}/$tail_log}"
  run_claude "phase-$n-repair-$stage" "$prompt"
  snapshot "chore(phase-$n): snapshot after repair"
  verify "phase-$n-verify-$stage-2" || stop "verify still failing after repair in phase $n ($stage)"
  say "verify passed after repair ($stage)"
}

# --- run -------------------------------------------------------------------
say "BubuBook unattended build: phases $START_PHASE to $END_PHASE, logs in $LOG_DIR"
snapshot "chore: snapshot before unattended run"

if [ "$START_PHASE" -eq 0 ] && [ ! -f docs/KICKOFF.md ]; then
  run_claude "kickoff" "$(extract kickoff)"
  snapshot "docs: kickoff notes"
fi

for n in $(seq "$START_PHASE" "$END_PHASE"); do
  CURRENT_PHASE="$n"
  say "===== Phase $n ====="
  if git show-ref --verify --quiet "refs/heads/phase-$n"; then
    git checkout -q "phase-$n" || stop "cannot switch to branch phase-$n"
  else
    git checkout -q -b "phase-$n" || stop "cannot create branch phase-$n"
  fi

  prompt="$(extract phase)";  run_claude "phase-$n-build" "${prompt//\{\{N\}\}/$n}"
  snapshot "chore(phase-$n): snapshot after build"
  gate "$n" "build"

  if [ "$SKIP_REVIEW" != "1" ]; then
    prompt="$(extract review)"; run_claude "phase-$n-review" "${prompt//\{\{N\}\}/$n}"
    snapshot "docs: review phase $n"
    if grep -q "VERDICT: PASS" "docs/reviews/phase-$n.md" 2>/dev/null; then
      say "review verdict PASS, no fix step"
    else
      prompt="$(extract fix)";  run_claude "phase-$n-fix" "${prompt//\{\{N\}\}/$n}"
      snapshot "chore(phase-$n): snapshot after fixes"
      gate "$n" "fix"
    fi
  fi
  git tag -f "phase-$n-done" >/dev/null
  say "Phase $n complete (tag phase-$n-done)"
done

say "ALL DONE. Final branch: phase-$END_PHASE. Nothing was pushed."
say "Read first: docs/reports/, docs/reviews/, docs/ASSUMPTIONS.md"
