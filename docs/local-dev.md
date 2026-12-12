# Local development (A1 shells)

Start the BFF health endpoint and React SPA **without** Temporal Cloud. Worker Cloud connect is story **A2**.

## Prerequisites

- Python 3.11+
- Node.js 20+ and npm

## FastAPI BFF

```bash
./scripts/start-api.sh
```

Verify:

```bash
curl -s http://127.0.0.1:8000/health
# {"status":"ok","service":"flowforge-bff"}
```

Hello stub: `GET http://127.0.0.1:8000/api/hello`

## React SPA

```bash
./scripts/start-spa.sh
```

Open [http://127.0.0.1:5173/](http://127.0.0.1:5173/). The shell shows Flowforge branding and can call the BFF hello endpoint when the API is running.

## Worker package (no Temporal)

```bash
./scripts/worker-hello.sh
```

Prints package identity with `temporal_connected=False`. Interpreter Workflow registration and Cloud auth land in later stories (A2/A4).

## Tests

```bash
# BFF
cd backend && source .venv/bin/activate && pytest

# Worker
cd worker && source .venv/bin/activate && pytest
```

## Out of scope for A1

- Temporal Cloud Namespace / API keys / mTLS (A2)
- Postgres Flow schema (A3)
- Interpreter Workflow + Search Attributes / Fairness (A4)
