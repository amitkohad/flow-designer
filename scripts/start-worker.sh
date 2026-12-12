#!/usr/bin/env bash
# Start Flowforge Temporal Worker (interpreter Workflow + Activities).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/python-venv.sh"
cd "$ROOT/worker"

if [[ -f "$ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set +a
fi

flowforge_activate_venv .venv

python -m pip install -q --upgrade pip
python -m pip install -q -e "$ROOT/packages/flowforge-temporal"
python -m pip install -q -e "$ROOT/packages/flowforge-ir"
python -m pip install -q -e ".[dev]"

exec python -m flowforge_worker.worker_main
