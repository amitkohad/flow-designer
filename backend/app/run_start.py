"""Shared helper: start FlowforgeFlow pinned to a published FlowVersion."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException
from flowforge_temporal import (
    TemporalConfigError,
    connect_temporal_client,
    load_temporal_config,
)
from flowforge_temporal.start import start_flowforge_flow
from sqlalchemy.orm import Session

from app.models import Flow, FlowVersion


async def start_pinned_run(
    db: Session,
    *,
    flow: Flow,
    version_row: FlowVersion,
    inputs: dict[str, Any] | None = None,
    workflow_id: str | None = None,
    trigger: str = "manual",
) -> dict[str, Any]:
    """Start interpreter Workflow for an immutable published version."""
    version = version_row.version
    flow_id = flow.id

    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Temporal connection failed: {exc}"
        ) from exc

    wf_id = workflow_id or f"flow-{flow_id}-v{version}-{uuid.uuid4().hex[:12]}"
    ir_payload = dict(version_row.ir)
    # Tenant id for Activity secret-store lookups (not a secret; also on SAs).
    ir_payload["tenant_id"] = flow.tenant_id
    if inputs:
        ir_payload = {**ir_payload, "inputs": inputs}

    try:
        handle = await start_flowforge_flow(
            client,
            task_queue=cfg.task_queue,
            workflow_id=wf_id,
            tenant_id=flow.tenant_id,
            flow_id=str(flow_id),
            flow_version=str(version),
            ir=ir_payload,
            memo={
                "flow_version_id": str(version_row.id),
                "content_hash": version_row.content_hash,
                "trigger": trigger,
            },
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Workflow start failed: {exc}"
        ) from exc

    return {
        "status": "started",
        "workflow_id": handle.id,
        "run_id": handle.result_run_id,
        "task_queue": cfg.task_queue,
        "flow_id": str(flow_id),
        "flow_version": version,
        "content_hash": version_row.content_hash,
        "trigger": trigger,
        "search_attributes": {
            "TenantId": flow.tenant_id,
            "FlowId": str(flow_id),
            "FlowVersion": str(version),
        },
        "fairness_key": flow.tenant_id,
    }
