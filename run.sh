#!/usr/bin/env bash
# Run the BAO harvest in the background under nohup.
# Usage:
#   ./run.sh              # full harvest
#   ./run.sh 1985-1987    # one periodical
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -d .venv ]]; then
  echo "creating venv"
  python3 -m venv .venv
fi
# shellcheck source=/dev/null
source .venv/bin/activate
pip install -q -r requirements.txt

# Stage 1 and 2 are cheap; always run them. They short-circuit on cached data.
python harvest_bao.py list
python harvest_bao.py index

ARGS=()
if [[ $# -ge 1 ]]; then
  ARGS=(--only "$1")
fi

nohup python -u harvest_bao.py download "${ARGS[@]}" > download.log 2>&1 &
echo $! > download.pid
echo "started PID $(cat download.pid) — tail -f download.log"
