#!/usr/bin/env bash
# Start Flowforge FastAPI BFF (health works without Temporal; Cloud routes need env).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/backend"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install -q --upgrade pip
python -m pip install -q -e "$ROOT/packages/flowforge-temporal"
python -m pip install -q -e "$ROOT/packages/flowforge-ir"
python -m pip install -q -e ".[dev]"

echo "Flowforge BFF → http://127.0.0.1:8000/health"
exec uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
