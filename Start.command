#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
if ! .venv/bin/python -c 'import fastapi, uvicorn, websockets, pymongo, pypdf' 2>/dev/null; then
  .venv/bin/python -m pip install -r backend/requirements.txt
fi
export RIQ_HOME="${RIQ_HOME:-$PWD/.runtime}"
# Reuse a matching release if already running. Leave older servers alone.
ready() {
  curl --noproxy '*' --max-time 1 --silent --fail "http://127.0.0.1:$1/api/v1/health" |
    grep -q '"service":"ResilienceIQ".*"storage":"mongodb"'
}
launch() {
  echo "ResilienceIQ · http://127.0.0.1:$1/"
  echo "Sign in to connect UiPath Orchestrator."
  echo "Your local workspace passwords are in $RIQ_HOME."
  open "http://127.0.0.1:$1/"
}
for port in 8766 8765; do
  if ready "$port"; then launch "$port"; exit 0; fi
done
port=8766
if lsof -nP -iTCP:8766 -sTCP:LISTEN >/dev/null; then port=8765; fi
echo "Keep this window open while using the app. Press Control+C here to stop."
(
 for attempt in {1..30}; do
  if ready "$port"; then launch "$port"; break; fi
  sleep 1
 done
) &
exec .venv/bin/python -m uvicorn backend.api:factory --factory --no-access-log --host 127.0.0.1 --port "$port"
