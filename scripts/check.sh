#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
if [ -z "${RIQ_PYTHON:-}" ] && [ -x .venv/Scripts/python.exe ]; then
  export RIQ_PYTHON="$(pwd -W)/.venv/Scripts/python.exe"
else
  export RIQ_PYTHON="${RIQ_PYTHON:-$PWD/.venv/bin/python}"
fi
bash -n Start.command
(cd frontend && npm run build)
"$RIQ_PYTHON" -m scripts.verify
