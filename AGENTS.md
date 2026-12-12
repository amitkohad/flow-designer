# Agent guide — Flowforge flow-designer

## Purpose

Application repo for **Flowforge**: FastAPI BFF + Temporal Python Workers + React SPA.

## Must follow

1. Specs live in `amitkohad/flow-forge-spec` (read constitution + feature `plan`/`tasks` before expanding scope).
2. Stack: **Python** Temporal SDK Workers, **FastAPI** BFF, **React** (Vite) SPA. Do not introduce a Node/TypeScript BFF or non-Python Workers without an ADR.
3. No Temporal Server fork. Secrets/PII never in Search Attributes.
4. Board workflow for stories: Backlog → Ready → In Progress → Review → Done.
5. Enrich issue/PR bodies with a short technical approach when implementing.

## Layout

```text
backend/   # FastAPI BFF
worker/    # temporalio Worker package
frontend/  # React SPA
scripts/   # local start helpers
docs/      # local development notes
```

## Local

See [docs/local-dev.md](docs/local-dev.md). API health and SPA run without Temporal. Cloud auth: [docs/temporal-cloud.md](docs/temporal-cloud.md).

## Tests

Prefer critical-path tests only (AC happy-path + key failure modes). Skip trivial helper coverage.
