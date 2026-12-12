#!/usr/bin/env bash
# Start Flowforge React SPA (Vite). Does not require Temporal or the BFF.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/frontend"

# Always sync deps: after merges (e.g. B1 added react-router-dom), a pre-existing
# node_modules alone is not enough — Vite then fails to resolve new imports.
npm install

echo "Flowforge SPA → http://127.0.0.1:5173/"
exec npm run dev -- --host 127.0.0.1 --port 5173
