#!/usr/bin/env bash
# Apply Alembic migrations for Flow / FlowVersion schema.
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

export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://flowforge:flowforge@127.0.0.1:5432/flowforge}"
exec alembic upgrade head
