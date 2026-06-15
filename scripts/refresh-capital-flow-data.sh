#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/home/bread/capital-flow-map"
LOG_DIR="$PROJECT_DIR/logs"
LOG_FILE="$LOG_DIR/data-refresh.log"
mkdir -p "$LOG_DIR"

cd "$PROJECT_DIR"

if npm run data:refresh >>"$LOG_FILE" 2>&1; then
  exit 0
fi

status=$?
{
  echo "Capital Flow data refresh failed with exit code $status"
  echo "Project: $PROJECT_DIR"
  echo "Log: $LOG_FILE"
  echo "Last 80 log lines:"
  tail -n 80 "$LOG_FILE"
} >&1
exit "$status"
