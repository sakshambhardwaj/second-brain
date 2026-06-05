#!/usr/bin/env bash
# Watch Apple Voice Memos for new recordings and run the Obsidian pipeline.
#
# Requires: fswatch (brew install fswatch)
# Requires: Full Disk Access for Terminal (or the launchd job binary)
#
# Usage:
#   ./scripts/watch-voice-memos.sh
#   VAULT=~/Projects/second-brain/obsidian-vault ./scripts/watch-voice-memos.sh

set -euo pipefail

ROOT="${ROOT:-$HOME/Projects/second-brain}"
RECORDINGS="$HOME/Library/Group Containers/group.com.apple.VoiceMemos.shared/Recordings"
PIPELINE="$ROOT/scripts/voice_memo_to_obsidian.py"
WIKI_INGEST="$ROOT/scripts/ingest_sources_to_wiki.py"
LOG="${LOG:-$ROOT/logs/voice-memo-watcher.log}"
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
DEBOUNCE_SEC="${DEBOUNCE_SEC:-8}"

mkdir -p "$(dirname "$LOG")"

if ! command -v fswatch >/dev/null 2>&1; then
  echo "Install fswatch: brew install fswatch"
  exit 1
fi

if [[ ! -d "$RECORDINGS" ]]; then
  echo "Voice Memos recordings dir not found: $RECORDINGS"
  echo "Record a memo with iCloud sync enabled, then retry."
  exit 1
fi

run_pipeline() {
  local ts
  ts="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
  echo "[$ts] change detected — running pipeline" >> "$LOG"
  /usr/bin/env python3 "$PIPELINE" --once >> "$LOG" 2>&1 || true
  /usr/bin/env python3 "$WIKI_INGEST" >> "$LOG" 2>&1 || true
}

echo "Watching $RECORDINGS (debounce ${DEBOUNCE_SEC}s, log: $LOG)"
echo "Press Ctrl+C to stop."

# Seed on startup.
run_pipeline

last_run=0
fswatch -0 \
  -e ".*" \
  -i ".*\\.(m4a|qta|db|db-wal|db-shm)$" \
  "$RECORDINGS" | while IFS= read -r -d '' _file; do
  now=$(date +%s)
  if (( now - last_run < DEBOUNCE_SEC )); then
    continue
  fi
  last_run=$now
  sleep "$DEBOUNCE_SEC"
  run_pipeline
done
