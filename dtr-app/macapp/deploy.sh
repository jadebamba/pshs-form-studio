#!/bin/bash
# Install the freshly built app into /Applications and wait until its engine answers.
#
# Replacing the bundle while LaunchServices still has the old copy registered can
# leave the first launch dead a few seconds after the window appears, so this
# retries instead of assuming the app came up.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
BUILT="$HERE/build/PSHS Form Studio.app"
TARGET="/Applications/PSHS Form Studio.app"
SUPPORT="$HOME/Library/Application Support/PSHS Form Studio"
LOG="$SUPPORT/app.log"
BINARY="PSHS Form Studio.app/Contents/MacOS/PSHSFormStudio"

[ -d "$BUILT" ] || { echo "not built: $BUILT"; exit 1; }

pkill -f "$BINARY" 2>/dev/null
for _ in $(seq 1 30); do
  pgrep -f "$BINARY" >/dev/null 2>&1 || break
  sleep 0.3
done

rm -rf "$TARGET"
cp -R "$BUILT" "$TARGET"
xattr -dr com.apple.quarantine "$TARGET" 2>/dev/null
sleep 2

open "$TARGET"
for attempt in 1 2 3; do
  for _ in $(seq 1 40); do
    port="$(grep -o 'http://127.0.0.1:[0-9]*/' "$LOG" 2>/dev/null | tail -1)"
    if [ -n "$port" ] && curl -sf -m 2 "${port}health" >/dev/null 2>&1; then
      echo "installed · app healthy at $port (attempt $attempt)"
      exit 0
    fi
    sleep 0.5
  done
  echo "attempt $attempt: no engine yet, reopening"
  open "$TARGET"
  sleep 3
done
echo "installed, but the engine never answered — check $LOG"
exit 1
