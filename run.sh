#!/usr/bin/env bash
# First run sets up a local virtualenv; later runs just start the app.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
  # Uses your installed Google Chrome. If you don't have Chrome, uncomment:
  # .venv/bin/python -m playwright install chromium
fi
PORT="${PORT:-8790}"
echo "Open http://localhost:$PORT in Chrome"
exec .venv/bin/uvicorn app.server:app --port "$PORT"
