# Local development

## Prerequisites

- Python 3.11+
- Node.js 20+ and npm

## FastAPI BFF

```bash
./scripts/start-api.sh
```

Verify (no Temporal required):

```bash
curl -s http://127.0.0.1:8000/health
# {"status":"ok","service":"flowforge-bff"}
```

## React SPA

```bash
./scripts/start-spa.sh
```

Open [http://127.0.0.1:5173/](http://127.0.0.1:5173/).

## Worker hello (offline)

```bash
./scripts/worker-hello.sh
```

## Temporal Cloud (A2)

Copy `.env.example` → `.env`, fill Cloud credentials, then see [temporal-cloud.md](./temporal-cloud.md).

Missing credentials produce a clear config error (HTTP 503 / non-zero exit) — no silent fallback.

## Postgres (A3 — Flow / FlowVersion)

Requires a local Postgres database. Defaults:

```text
DATABASE_URL=postgresql+psycopg://flowforge:flowforge@127.0.0.1:5432/flowforge
```

Create DB/user once, then migrate:

```bash
# as postgres superuser
createuser flowforge -P   # password: flowforge
createdb -O flowforge flowforge
createdb -O flowforge flowforge_test

./scripts/migrate-db.sh
```

Draft round-trip (BFF must be running after migrate):

```bash
curl -s -X POST http://127.0.0.1:8000/api/flows \
  -H 'content-type: application/json' \
  -d '{"tenant_id":"acme","name":"Demo","draft_graph":{"nodes":[],"edges":[]}}'

# PUT /api/flows/{id}/draft with a graph body, then GET /api/flows/{id}
```

## Tests (critical paths)

```bash
# Shared Temporal config/connect AC tests
cd packages/flowforge-temporal
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]" 2>/dev/null || pip install -e .. && pip install -e ".[dev]"
# Prefer:
pip install -e .
pip install pytest pytest-asyncio
pytest

# BFF health + Flow draft AC
cd backend && source .venv/bin/activate && pytest
```

## Later stories

- Interpreter Workflow + Search Attributes / Fairness (A4)
- Full Flows home / publish UI (later stories)
