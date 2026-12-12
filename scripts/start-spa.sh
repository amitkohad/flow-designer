#!/usr/bin/env bash
# Start Flowforge React SPA (Vite). Does not require Temporal or the BFF.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/frontend"

if [[ ! -d node_modules ]]; then
  npm install
fi

echo "Flowforge SPA → http://127.0.0.1:5173/"
exec npm run dev -- --host 127.0.0.1 --port 5173
