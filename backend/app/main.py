"""Flowforge BFF — health, Temporal, Flows, runs, schedules, connectors, RBAC, approvals, H1 publish."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from flowforge_temporal import (
    TemporalConfigError,
    connect_temporal_client,
    load_temporal_config,
)

from app import publish_gate as _publish_gate  # noqa: F401 — immutability guard
from app.approvals import router as approvals_router
from app.audit_api import router as audit_router
from app.authz import AuthzMiddleware
from app.connectors import router as connectors_router
from app.flows import router as flows_router
from app.runs import router as runs_router
from app.schedules import router as schedules_router
from app.webhooks import router as webhooks_router
from app.workflows_api import router as workflows_router

app = FastAPI(
    title="Flowforge BFF",
    version="0.1.0",
    description=(
        "Platform BFF: Temporal Cloud auth (A2), Flow schema (A3), "
        "interpreter Workflow start + Search Attributes / Fairness (A4), "
        "Flows home list/search (B1), linear IR publish + version-pinned runs (B2), "
        "Run now + webhook triggers (B3), immutable FlowVersion + validation gate (H1), "
        "Runs Visibility list + Describe (F1), "
        "Temporal Schedules (E1), "
        "Connectors catalog + secret store (G1), product RBAC v0 (I1), "
        "HumanApproval inbox projection (D1), "
        "audit + version history + tenant isolation (I2)."
    ),
)

# Authz before CORS so principal is available; CORS still outermost for preflight.
app.add_middleware(AuthzMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(flows_router)
app.include_router(runs_router)
app.include_router(webhooks_router)
app.include_router(workflows_router)
app.include_router(approvals_router)
app.include_router(schedules_router)
app.include_router(connectors_router)
app.include_router(audit_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness — no Temporal dependency."""
    return {"status": "ok", "service": "flowforge-bff"}


@app.get("/api/hello")
def hello() -> dict[str, str]:
    """Runnable stub used by the SPA shell."""
    return {
        "message": "Hello from Flowforge BFF",
        "temporal": "configure-via-env",
    }


@app.get("/api/temporal/config")
def temporal_config() -> dict:
    """
    Validate and return non-secret Temporal config.

    Missing credentials → HTTP 503 with a clear error (no silent fallback).
    """
    try:
        cfg = load_temporal_config()
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "configured", **cfg.public_dict()}


@app.post("/api/temporal/connect")
async def temporal_connect() -> dict:
    """
    Attempt a Temporal Cloud client connection using env credentials.

    Missing credentials → HTTP 503 with a clear error (no silent fallback).
    """
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # connection/runtime failures after config OK
        raise HTTPException(
            status_code=502,
            detail=f"Temporal connection failed: {exc}",
        ) from exc

    return {
        "status": "connected",
        "namespace": client.namespace,
        "identity": client.identity,
        **cfg.public_dict(),
    }
