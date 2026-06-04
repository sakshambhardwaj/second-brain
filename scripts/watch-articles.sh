#!/usr/bin/env bash
# Watch obsidian-vault/sources/ for new files and queue ingest via NanoClaw IPC.
# Requires: fswatch (brew install fswatch)
#
# Usage:
#   ./scripts/watch-articles.sh
#   NANOCLAW_ROOT=~/Projects/second-brain/nanoclaw ./scripts/watch-articles.sh

set -euo pipefail

VAULT="${VAULT:-$HOME/Projects/second-brain/obsidian-vault}"
SOURCES="$VAULT/sources"
NANOCLAW_ROOT="${NANOCLAW_ROOT:-$HOME/Projects/second-brain/nanoclaw}"
LOG="${LOG:-$HOME/Projects/second-brain/logs/article-watcher.log}"

mkdir -p "$(dirname "$LOG")"

if ! command -v fswatch >/dev/null 2>&1; then
  echo "Install fswatch: brew install fswatch"
  exit 1
fi

echo "Watching $SOURCES (log: $LOG)"
echo "New files will append ingest tasks — wire to NanoClaw IPC when service is running."

ingest_file() {
  local path="$1"
  local name
  name="$(basename "$path")"
  local ts
  ts="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
  echo "[$ts] NEW: $name" >> "$LOG"

  # TODO after nanoclaw.sh: drop IPC task or use agent messaging
  # Example placeholder — replace with your main group's IPC path:
  # echo "{\"type\":\"ingest\",\"path\":\"$path\"}" > "$NANOCLAW_ROOT/data/ipc/main/tasks/ingest-$ts.json"

  echo "[$ts] Queued ingest for: $name (see $LOG)"
}

fswatch -0 -e ".*" -i ".*\\.(md|pdf|txt|html)$" "$SOURCES" | while IFS= read -r -d '' file; do
  ingest_file "$file"
done
