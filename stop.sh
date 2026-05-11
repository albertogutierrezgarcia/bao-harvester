#!/usr/bin/env bash
# Stop a running harvest. Safe: downloads are resumable.
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -f download.pid ]]; then
  echo "no download.pid found; nothing to stop"
  exit 0
fi

PID=$(cat download.pid)
if kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  echo "sent SIGTERM to PID $PID"
else
  echo "PID $PID is not running"
fi
rm -f download.pid
