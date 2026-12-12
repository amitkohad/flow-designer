#!/usr/bin/env bash
# Validate Temporal env via BFF (expects API already running, or starts briefly).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE_URL="${FLOWFORGE_BFF_URL:-http://127.0.0.1:8000}"

echo "GET ${BASE_URL}/api/temporal/config"
curl -sS -w "\nHTTP %{http_code}\n" "${BASE_URL}/api/temporal/config" || true
echo
echo "POST ${BASE_URL}/api/temporal/connect"
curl -sS -X POST -w "\nHTTP %{http_code}\n" "${BASE_URL}/api/temporal/connect" || true
