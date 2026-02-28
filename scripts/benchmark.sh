#!/usr/bin/env bash
set -euo pipefail

# scripts/benchmark.sh
# Outputs stable key:value lines so you can parse/log:
# - out_size, extensions_size, startup_ms, total_rss_mb, ready_marker

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$REPO_ROOT/scripts/code.sh"

USER_DATA="/tmp/clite-userdata"
EXT_DIR="/tmp/clite-ext"
LOG="/tmp/clite-bench.log"

# --- helpers ---------------------------------------------------------------

# Return all descendant PIDs of a root PID (BFS), macOS-compatible.
# IMPORTANT: normalize to space-separated tokens to avoid awk newline warnings.
descendants() {
  local root="$1"
  local queue="$root"
  local out=""

  while [ -n "$queue" ]; do
    # Extract first token (PID) from queue
    local pid="${queue%% *}"
    # Remove it from the queue
    if [[ "$queue" == *" "* ]]; then
      queue="${queue#"$pid "}"
    else
      queue=""
    fi

    # Guard: pid should be numeric
    if ! [[ "$pid" =~ ^[0-9]+$ ]]; then
      continue
    fi

    out="$out $pid"

    # children of pid (newline-separated -> convert to space-separated)
    local kids
    kids="$(ps -axo ppid=,pid= | awk -v p="$pid" '$1==p {print $2}' | tr '\n' ' ' | xargs || true)"

    if [ -n "${kids:-}" ]; then
      # Append kids to queue (space-separated)
      queue="${queue} ${kids}"
      # Normalize whitespace
      queue="$(echo "$queue" | xargs || true)"
    fi
  done

  # unique
  echo "$out" | tr ' ' '\n' | awk 'NF' | sort -n | uniq
}

kill_tree() {
  local root="$1"
  local pids
  pids="$(descendants "$root")"

  # Try graceful first
  while read -r p; do
    kill "$p" >/dev/null 2>&1 || true
  done <<< "$pids"

  sleep 1

  # Then force any stragglers
  while read -r p; do
    kill -9 "$p" >/dev/null 2>&1 || true
  done <<< "$pids"
}

# --- prep ------------------------------------------------------------------

rm -rf "$USER_DATA" "$EXT_DIR" "$LOG"
mkdir -p "$USER_DATA" "$EXT_DIR"

# --- size metrics ----------------------------------------------------------

SIZE_OUT="$(du -sh "$REPO_ROOT/out" 2>/dev/null | awk '{print $1}')"
SIZE_EXT="$(du -sh "$REPO_ROOT/extensions" 2>/dev/null | awk '{print $1}')"

echo "== size =="
echo "out/: ${SIZE_OUT:-NA}"
echo "extensions/: ${SIZE_EXT:-NA}"

# Stable keys for loggers:
echo "out_size: ${SIZE_OUT:-NA}"
echo "extensions_size: ${SIZE_EXT:-NA}"

# --- launch + startup timing ------------------------------------------------

echo "== launch =="

"$APP" \
  --user-data-dir "$USER_DATA" \
  --extensions-dir "$EXT_DIR" \
  --disable-extensions \
  --disable-workspace-trust \
  --skip-welcome \
  --skip-release-notes \
  --log trace \
  --force \
  . \
  >"$LOG" 2>&1 &

ROOT_PID=$!

START_NS="$(python3 - <<'PY'
import time
print(time.time_ns())
PY
)"

READY_LINE=""
for _ in $(seq 1 300); do
  if grep -qE "workbench.*startup" "$LOG" 2>/dev/null; then
    READY_LINE="workbench"
    break
  fi
  if grep -qE "Lifecycle#ready" "$LOG" 2>/dev/null; then
    READY_LINE="lifecycle"
    break
  fi
  if grep -qE "Workbench.*is ready|workbench.*ready" "$LOG" 2>/dev/null; then
    READY_LINE="workbench_ready"
    break
  fi
  sleep 0.1
done

END_NS="$(python3 - <<'PY'
import time
print(time.time_ns())
PY
)"

ELAPSED_MS=$(( (END_NS - START_NS) / 1000000 ))

echo "ready_marker: ${READY_LINE:-NOT_FOUND}"
echo "startup_ms: $ELAPSED_MS"

# --- fork-only memory snapshot ---------------------------------------------

sleep 20

echo "== memory (fork only RSS) =="

PIDS="$(descendants "$ROOT_PID")"

TOTAL_RSS_KB=0
printf "%-7s %-10s %s\n" "pid" "rss_kb" "command"

while read -r p; do
  row="$(ps -o pid=,rss=,command= -p "$p" 2>/dev/null || true)"
  if [ -n "$row" ]; then
    echo "$row"
    rss="$(echo "$row" | awk '{print $2}')"
    if [[ "${rss:-}" =~ ^[0-9]+$ ]]; then
      TOTAL_RSS_KB=$((TOTAL_RSS_KB + rss))
    fi
  fi
done <<< "$PIDS"

TOTAL_RSS_MB="$(python3 - <<PY
print(round($TOTAL_RSS_KB/1024, 2))
PY
)"

echo "total_rss_kb: $TOTAL_RSS_KB"
echo "total_rss_mb: $TOTAL_RSS_MB"

# --- cleanup ---------------------------------------------------------------

kill_tree "$ROOT_PID" || true
