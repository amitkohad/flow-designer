"""BFF endpoints to start the interpreter Workflow (A4)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, status
from flowforge_temporal import (
    TemporalConfigError,
    connect_temporal_client,
    load_temporal_config,
)
from flowforge_temporal.start import start_flowforge_flow
from pydantic import BaseModel, Field

from app.authz import RequireOperateRun

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


class StartWorkflowBody(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=128)
    flow_id: str = Field(min_length=1, max_length=128)
    flow_version: str = Field(min_length=1, max_length=64)
    ir: dict[str, Any] = Field(default_factory=dict)
    workflow_id: str | None = Field(default=None, max_length=200)


@router.post("/start", status_code=status.HTTP_201_CREATED)
async def start_workflow(
    body: StartWorkflowBody,
    _principal: RequireOperateRun,
) -> dict[str, Any]:
    """
    Start FlowforgeFlow on the configured task queue.

    Sets Search Attributes TenantId, FlowId, FlowVersion and Fairness key = tenant.
    """
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Temporal connection failed: {exc}"
        ) from exc

    workflow_id = body.workflow_id or f"flow-{body.flow_id}-{uuid.uuid4().hex[:12]}"
    try:
        handle = await start_flowforge_flow(
            client,
            task_queue=cfg.task_queue,
            workflow_id=workflow_id,
            tenant_id=body.tenant_id,
            flow_id=body.flow_id,
            flow_version=body.flow_version,
            ir=body.ir,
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
        "search_attributes": {
            "TenantId": body.tenant_id,
            "FlowId": body.flow_id,
            "FlowVersion": body.flow_version,
        },
        "fairness_key": body.tenant_id,
    }
