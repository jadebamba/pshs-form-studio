#!/bin/sh
# Start the DTR generator on http://127.0.0.1:8765
set -e
cd "$(dirname "$0")"

# already running? just bring it up instead of failing on a busy port
if curl -s -m 1 http://127.0.0.1:8765/health >/dev/null 2>&1; then
  echo "PSHS Form Studio is already running at http://127.0.0.1:8765/"
  command -v open >/dev/null 2>&1 && open "http://127.0.0.1:8765/"
  exit 0
fi
if [ ! -d .venv ]; then
  echo "creating .venv (one time)…"
  python3 -m venv .venv
fi
./.venv/bin/python -m pip install -q --upgrade pip
./.venv/bin/python -m pip install -q -r requirements.txt
exec ./.venv/bin/python server.py "$@"
