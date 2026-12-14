# Local development

## Prerequisites

- Python 3.11+
- Node.js 20+ and npm

On Windows, run the `.sh` scripts from Git Bash. The Python scripts accept Python on `python3`, `python`, or the `py -3` launcher.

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

`start-spa.sh` runs `npm install` every time so new dependencies (for example `react-router-dom` after Flows home) resolve after you pull. If you start Vite by hand, run `cd frontend && npm install` after pulls that touch `package.json` / `package-lock.json`.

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

## Interpreter Worker + start (A4)

With Temporal credentials configured:

```bash
# Terminal 1 — Worker (registers FlowforgeFlow + Activities)
./scripts/start-worker.sh

# Terminal 2 — BFF, then start a run (Fairness key = tenant; SAs set)
curl -s -X POST http://127.0.0.1:8000/api/workflows/start \
  -H 'content-type: application/json' \
  -d '{
    "tenant_id":"acme",
    "flow_id":"flow-demo",
    "flow_version":"1",
    "ir":{"nodes":[{"id":"n1","type":"End"}],"edges":[]}
  }'
```

Search Attributes on start: `TenantId`, `FlowId`, `FlowVersion` (keywords only — never secrets).  
Fairness: `priority.fairness_key = tenant_id`.

## Runs list via Visibility (F1)

With Temporal credentials configured (and custom SAs registered on the Namespace):

```bash
# Visibility-backed list (eventually consistent) — filter by FlowId
curl -s "http://127.0.0.1:8000/api/runs?tenant_id=acme&flow_id=$FLOW_ID"

# Authoritative detail via Describe
curl -s "http://127.0.0.1:8000/api/runs/wf-id-here"
```

SPA: open [http://127.0.0.1:5173/runs](http://127.0.0.1:5173/runs), filter by FlowId, open a row for Describe state.

## Run detail timeline + Cancel/Terminate (F2)

Open a run detail page for step timeline (IR cursor + Activity history), event-history slice, and Operator Cancel/Terminate (confirm dialogs):

```bash
# Authoritative detail includes timeline + history_events
curl -s "http://127.0.0.1:8000/api/runs/$WF_ID?run_id=$RUN_ID" \
  -H "X-Flowforge-Roles: operator"

# Cancel / Terminate (requires operator role)
curl -s -X POST "http://127.0.0.1:8000/api/runs/$WF_ID/cancel" \
  -H "content-type: application/json" \
  -H "X-Flowforge-User: priya" \
  -H "X-Flowforge-Roles: operator" \
  -d '{"reason":"stuck","run_id":"'"$RUN_ID"'"}'

curl -s -X POST "http://127.0.0.1:8000/api/runs/$WF_ID/terminate" \
  -H "content-type: application/json" \
  -H "X-Flowforge-User: priya" \
  -H "X-Flowforge-Roles: operator" \
  -d '{"reason":"force","run_id":"'"$RUN_ID"'"}'
```

## Immutable FlowVersion publish + pinned run (B2 / H1)

Draft a Manual → HTTP → End graph, publish (validation gate + content hash), then start a run pinned to that version. Publishing vN+1 never mutates prior versions — in-flight runs stay on their pinned IR.

```bash
FLOW_ID=$(curl -s -X POST http://127.0.0.1:8000/api/flows \
  -H 'content-type: application/json' \
  -d '{
    "tenant_id":"acme",
    "name":"B2 demo",
    "draft_graph":{
      "nodes":[
        {"id":"n1","type":"Manual","data":{"label":"Start"}},
        {"id":"n2","type":"HTTP","data":{"method":"GET","url":"https://example.com"}},
        {"id":"n3","type":"End"}
      ],
      "edges":[
        {"id":"e1","source":"n1","target":"n2"},
        {"id":"e2","source":"n2","target":"n3"}
      ]
    }
  }' | python3 -c 'import sys,json; print(json.load(sys.stdin)["id"])')

curl -s -X POST "http://127.0.0.1:8000/api/flows/$FLOW_ID/publish" \
  -H 'content-type: application/json' \
  -d '{"changelog":"b2"}'

# Requires Worker + Temporal credentials
curl -s -X POST "http://127.0.0.1:8000/api/flows/$FLOW_ID/versions/1/runs" \
  -H 'content-type: application/json' \
  -d '{}'
```

Invalid graphs return HTTP 422 with actionable `errors` and do not create a version.

## Tests (critical paths)

```bash
# Shared IR validation/compile
cd packages/flowforge-ir && python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest

# Shared Temporal config/connect AC tests
cd packages/flowforge-temporal && python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest

# BFF + Worker (A3/A4 + B2 publish / linear interpreter)
cd backend && source .venv/bin/activate
pip install -e ../packages/flowforge-temporal -e ../packages/flowforge-ir -e ".[dev]"
pytest

cd worker && source .venv/bin/activate
pip install -e ../packages/flowforge-temporal -e ../packages/flowforge-ir -e ".[dev]"
pytest
```

## Flows home (B1)

With Postgres migrated and the BFF + SPA running:

1. Open [http://127.0.0.1:5173/flows](http://127.0.0.1:5173/flows) — Acme Ops shell, sidebar, copper **New flow**.
2. Search/filter listed flows; a row opens the Designer shell at `/flows/:id`.
3. **New flow** creates an empty editable draft and navigates to the Designer shell.

```bash
# Frontend critical-path tests
cd frontend && npm test

# BFF Flows home list/search tests (included in backend pytest)
cd backend && source .venv/bin/activate && pytest
```


## Triggers (B3)

Published flows support **Run now** from the Designer toolbar (latest `flow_version` + optional JSON inputs). Configure a webhook under the same toolbar; `POST /api/webhooks/{token}` starts a run pinned to that version.

## Audit + version history + tenant isolation (I2)

- Publish and approval write `audit_events` (who/when). Query: `GET /api/audit/events?tenant_id=acme`
- Version history: `GET /api/flows/{id}/versions?tenant_id=acme` — also **Version history** in Designer
- Tenant-scoped flow routes require `tenant_id`; cross-tenant ids return **404**

```bash
./scripts/migrate-db.sh   # applies audit_events + published_by
```

## Product RBAC v0 (I1)

BFF gates mutate/operate/approve routes using headers (separate from Temporal Cloud auth):

```text
X-Flowforge-User: priya-shah
X-Flowforge-Roles: editor,publisher,operator,approver
```

Roles map to permissions: `editor`→edit drafts, `publisher`→publish, `operator`→run/cancel, `approver`→Submit decision. Unauthorized calls return HTTP **403** with `detail.message=forbidden`.

The SPA defaults to `editor,publisher,operator` (no Approver) so **Approvals → Submit decision** shows **Forbidden**. Override with `VITE_FLOWFORGE_ROLES` or `localStorage.flowforge.roles`.

Example:

```bash
# Editor cannot publish
curl -s -o /dev/null -w '%{http_code}\n' -X POST \
  "http://127.0.0.1:8000/api/flows/$FLOW_ID/publish" \
  -H 'content-type: application/json' \
  -H 'X-Flowforge-Roles: editor' \
  -d '{"changelog":"x"}'
# 403

# Approvals Submit without Approver → 403
curl -s -o /dev/null -w '%{http_code}\n' -X POST \
  http://127.0.0.1:8000/api/approvals/decisions \
  -H 'content-type: application/json' \
  -H 'X-Flowforge-Roles: editor,publisher,operator' \
  -d '{"task_id":"demo-approve-vendor","decision":"approve"}'
```

## HTTP + notify Activities (G2)

HTTP nodes accept `retry_preset` (`default` / `aggressive` / `none`) and `use_connector_secret`. When enabled, the Python `http_request` Activity loads Authorization (or configured header) from the HTTP connector secret store — never from Workflow args or Visibility.

Notify nodes (`Notify`) run the `notify` Activity for Slack (webhook/token) or email (SMTP). Credentials come from the Email/Slack connector instance in the secret store.

Designer: click an HTTP or Notify node to edit method/URL/channel/message/retry/secret flags. Insert catalog includes **Notify**.

```bash
cd worker && source .venv/bin/activate
pip install -e ../packages/flowforge-temporal -e ../packages/flowforge-ir -e ".[dev]"
pytest tests/test_http_notify_g2.py
```

## Connectors catalog + secret store (G1)

MVP pack (HTTP, Webhook, Email/Slack notify, Python sandbox) is listed under **Connectors**. Configure actions write credentials into the encrypted secret store (`secrets` table via Fernet) and upsert `connector_instances` — never Temporal Workflow payloads or Search Attributes / Visibility.

Optional env:

```text
SECRET_STORE_KEY=<fernet-key-or-passphrase>
```

Local/dev falls back to a derived key when unset. After migrate:

```bash
./scripts/migrate-db.sh

curl -s 'http://127.0.0.1:8000/api/connectors?tenant_id=acme'

curl -s -X PUT 'http://127.0.0.1:8000/api/connectors/http/configure' \
  -H 'content-type: application/json' \
  -d '{"tenant_id":"acme","credentials":{"auth_header_name":"Authorization","auth_header_value":"Bearer …"}}'
```

SPA: [http://127.0.0.1:5173/connectors](http://127.0.0.1:5173/connectors).

## Schedules (E1)

**Schedules → New schedule** creates a Temporal Schedule for a published `flow_version` (daily calendar cadence, timezone, **Skip if previous running**). Preview lists next fires before/after create. BFF wraps Temporal Schedule APIs — no custom cron in Workers. Create/pause require Operator (`operate_run`).

```bash
# Schedule helper + BFF tests
cd packages/flowforge-temporal && pytest
cd backend && pytest tests/test_schedules_e1.py
cd frontend && npm test -- SchedulesPage
```

## Out of scope / later

- Full canvas / publish modal UI (Epic H)
- Human approval Temporal Update + inbox projection (Epic D)
- HTTP/notify Activity wiring that *consumes* SecretRef (G2)
- Schedule pause/resume UI (E2)
- Audit events + version history UI (I2)
