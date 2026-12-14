# Flowforge — flow-designer

Application repo for **Flowforge**: Temporal-backed LCNC platform.

| Package | Role |
| --- | --- |
| `backend/` | FastAPI BFF |
| `worker/` | Temporal Python SDK Worker package |
| `frontend/` | React (Vite) SPA |
| `packages/flowforge-temporal/` | Shared Temporal Cloud config/connect |
| `packages/flowforge-ir/` | Linear IR schema + publish validation (B2) |

Specs: [amitkohad/flow-forge-spec](https://github.com/amitkohad/flow-forge-spec) (`specs/001-workflow-automation`).

## Quick start

```bash
# Terminal 1 — BFF health (no Temporal required)
./scripts/start-api.sh

# Terminal 2 — SPA shell
./scripts/start-spa.sh

# Optional — Worker hello stub (offline)
./scripts/worker-hello.sh

# With Temporal env configured — interpreter Worker (A4)
./scripts/start-worker.sh
```

- Health: http://127.0.0.1:8000/health  
- SPA: http://127.0.0.1:5173/

Temporal Cloud auth (A2): copy `.env.example` → `.env`, then see [docs/temporal-cloud.md](docs/temporal-cloud.md).

Details: [docs/local-dev.md](docs/local-dev.md).

- Postgres Flow schema (A3): `./scripts/migrate-db.sh` then draft APIs under `/api/flows`
- Interpreter start (A4): `POST /api/workflows/start` with TenantId/FlowId/FlowVersion SAs + Fairness key = tenant
- Linear IR publish (B2): `POST /api/flows/{id}/publish` then `POST /api/flows/{id}/versions/{n}/runs`
- Runs Visibility (F1): `GET /api/runs?flow_id=` (eventually consistent) · `GET /api/runs/{workflow_id}` Describe · SPA `/runs`
- Run detail timeline + Cancel/Terminate (F2): history/IR timeline · event slice · Operator confirm actions
- Product RBAC v0 (I1): `X-Flowforge-Roles` gates edit/publish/operate/approve (`POST /api/approvals/decisions`)

## Stack constraints

Temporal Python SDK Workers + FastAPI BFF + React SPA; interpreter Workflow; no Temporal Server fork; secrets never in Search Attributes.
