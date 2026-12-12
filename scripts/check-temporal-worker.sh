#!/usr/bin/env bash
# Attempt Worker Temporal Cloud connect using env credentials.
# Missing credentials → non-zero exit and a clear error (no silent fallback).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/scripts/python-venv.sh"
cd "$ROOT/worker"

flowforge_activate_venv .venv

python -m pip install -q --upgrade pip
python -m pip install -q -e "$ROOT/packages/flowforge-temporal"
python -m pip install -q -e "$ROOT/packages/flowforge-ir"
python -m pip install -q -e ".[dev]"

exec python -m flowforge_worker.connect_check
