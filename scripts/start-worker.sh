#!/usr/bin/env bash
# Start Flowforge Temporal Worker (interpreter Workflow + Activities).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/worker"

if [[ -f "$ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set +a
fi

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install -q --upgrade pip
python -m pip install -q -e "$ROOT/packages/flowforge-temporal"
python -m pip install -q -e "$ROOT/packages/flowforge-ir"
python -m pip install -q -e ".[dev]"

exec python -m flowforge_worker.worker_main
