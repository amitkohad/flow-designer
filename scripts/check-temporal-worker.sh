#!/usr/bin/env bash
# Attempt Worker Temporal Cloud connect using env credentials.
# Missing credentials → non-zero exit and a clear error (no silent fallback).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/worker"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install -q --upgrade pip
python -m pip install -q -e "$ROOT/packages/flowforge-temporal"
python -m pip install -q -e "$ROOT/packages/flowforge-ir"
python -m pip install -q -e ".[dev]"

exec python -m flowforge_worker.connect_check
