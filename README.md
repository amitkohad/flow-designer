# Flowforge — flow-designer

Application repo for **Flowforge**: Temporal-backed LCNC platform.

| Package | Role |
| --- | --- |
| `backend/` | FastAPI BFF |
| `worker/` | Temporal Python SDK Worker package |
| `frontend/` | React (Vite) SPA |

Specs: [amitkohad/flow-forge-spec](https://github.com/amitkohad/flow-forge-spec) (`specs/001-workflow-automation`).

## Quick start (no Temporal yet)

```bash
# Terminal 1 — BFF health
./scripts/start-api.sh

# Terminal 2 — SPA shell
./scripts/start-spa.sh

# Optional — Worker hello stub (offline)
./scripts/worker-hello.sh
```

- Health: http://127.0.0.1:8000/health  
- SPA: http://127.0.0.1:5173/

Details: [docs/local-dev.md](docs/local-dev.md).

## Stack constraints

Temporal Python SDK Workers + FastAPI BFF + React SPA; interpreter Workflow; no Temporal Server fork; secrets never in Search Attributes.
