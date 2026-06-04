#!/usr/bin/env bash
# Sync Obsidian vault to a remote host (e.g. Raspberry Pi) for 24/7 ingest.
# Balakrishnan uses iCloud + rsync; this script is for direct LAN/rsync when ready.
#
# Usage:
#   REMOTE=user@pi.local REMOTE_PATH=/home/user/obsidian-vault ./scripts/sync-obsidian-to-remote.sh

set -euo pipefail

VAULT="${VAULT:-$HOME/Projects/second-brain/obsidian-vault}"
REMOTE="${REMOTE:-}"
REMOTE_PATH="${REMOTE_PATH:-~/obsidian-vault}"

if [[ -z "$REMOTE" ]]; then
  echo "Set REMOTE=user@hostname for rsync target."
  echo "Example: REMOTE=pi@192.168.1.50 ./scripts/sync-obsidian-to-remote.sh"
  exit 1
fi

rsync -avz --delete \
  --exclude '.obsidian/workspace*.json' \
  --exclude '.DS_Store' \
  "$VAULT/" "$REMOTE:$REMOTE_PATH/"

echo "Synced $VAULT → $REMOTE:$REMOTE_PATH"
