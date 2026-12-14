# Temporal Cloud auth wiring (A2)

Flowforge connects to **Temporal Cloud** via the Temporal Python SDK. There is no Temporal Server fork. Credentials never go in Search Attributes.

Shared helpers live in `packages/flowforge-temporal` and are used by the FastAPI BFF and the Worker package.

## Required secrets / env

| Variable | Required | Purpose |
| --- | --- | --- |
| `TEMPORAL_ADDRESS` | yes | gRPC host, e.g. `ns.account.tmprl.cloud:7233` |
| `TEMPORAL_NAMESPACE` | yes | Namespace id, e.g. `ns.account` |
| `TEMPORAL_API_KEY` | API-key mode | Cloud API key |
| `TEMPORAL_TLS_CLIENT_CERT_PATH` | mTLS mode | Client certificate PEM path |
| `TEMPORAL_TLS_CLIENT_KEY_PATH` | mTLS mode | Client private key PEM path |
| `TEMPORAL_TLS_SERVER_ROOT_CA_PATH` | optional | Custom server CA PEM |
| `TEMPORAL_AUTH_MODE` | optional | `api_key` or `mtls` (auto-detected if omitted) |
| `TEMPORAL_TASK_QUEUE` | optional | Defaults to `flowforge` |

See `.env.example`. Load secrets from your secret store / shell env — do not commit values.

## Behavior

- **Configured credentials** → BFF `POST /api/temporal/connect` and `./scripts/check-temporal-worker.sh` open a Temporal client.
- **Missing credentials** → clear `TemporalConfigError` / HTTP 503. **No silent fallback** to localhost Temporal.

## Commands

```bash
# BFF must be running (./scripts/start-api.sh)
./scripts/check-temporal-bff.sh

# Worker package connect check
./scripts/check-temporal-worker.sh
```

Health (`GET /health`) and the SPA still run without Temporal.

## Custom Search Attributes (A4 / F1 T001)

Register these **Keyword** Search Attributes on the Namespace before production starts
(Temporal Cloud UI → Namespace → Search Attributes, or `tcld` / `temporal` operator):

| Name | Type |
| --- | --- |
| `TenantId` | Keyword |
| `FlowId` | Keyword |
| `FlowVersion` | Keyword |

Example (`tcld` / operator CLI shapes vary by account tooling):

```bash
# Illustrative — use your Cloud account’s SA create command
temporal operator search-attribute create --name TenantId --type Keyword
temporal operator search-attribute create --name FlowId --type Keyword
temporal operator search-attribute create --name FlowVersion --type Keyword
```

Code keys live in `packages/flowforge-temporal` (`CUSTOM_SEARCH_ATTRIBUTE_KEYS`).  
Local WorkflowEnvironment tests pass `search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS)`.

**Never** store secrets or PII in Search Attributes (Visibility indexes plain values).  
Fairness key on start = `tenant_id`.

## Runs Visibility list (F1)

- `GET /api/runs?tenant_id=&flow_id=&flow_version=&status=` — Temporal Visibility List Filters (eventually consistent).
- `GET /api/runs/{workflow_id}?run_id=` — `DescribeWorkflowExecution` (authoritative).
- SPA: `/runs` filter by FlowId; `/runs/:workflowId` opens Describe detail with UX copy for eventual consistency.

## Worker (A4)

```bash
./scripts/start-worker.sh
```

Registers `FlowforgeFlow` + `noop` Activity on `TEMPORAL_TASK_QUEUE`.

## Out of scope (later stories)

- Full IR node interpreter beyond noop stub
- Postgres Flow schema (A3 — see local-dev.md)
