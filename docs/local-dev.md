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

# BFF health
cd backend && source .venv/bin/activate && pytest
```

## Later stories

- Postgres Flow schema (A3)
- Interpreter Workflow + Search Attributes / Fairness (A4)
