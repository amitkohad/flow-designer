"""Runs browser BFF — Visibility list + Describe detail (F1) + I1 cancel gate."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Path, Query
from flowforge_temporal import (
    TemporalConfigError,
    connect_temporal_client,
    describe_flowforge_run,
    list_flowforge_runs,
    load_temporal_config,
)
from pydantic import BaseModel, Field
from temporalio.service import RPCError

from app.authz import RequireOperateRun
from app.schemas import RunDetail, RunListItem

router = APIRouter(prefix="/api/runs", tags=["runs"])

_LIST_CONSISTENCY_NOTE = (
    "Runs list is backed by Temporal Visibility and is eventually consistent — "
    "it may lag briefly after start or status changes. Open a run for "
    "authoritative Describe state. Search Attributes carry only opaque ids "
    "(TenantId, FlowId, FlowVersion) — never secrets or PII."
)


class CancelRunBody(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


@router.get("")
async def list_runs(
    tenant_id: str = Query(default="acme", min_length=1, max_length=128),
    flow_id: str | None = Query(default=None, max_length=200),
    flow_version: str | None = Query(default=None, max_length=64),
    status: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict:
    """
    List runs via Temporal Visibility List Filters.

    Filter by FlowId (and optional TenantId / FlowVersion / status). Results are
    eventually consistent — detail uses Describe instead.
    """
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
        rows = await list_flowforge_runs(
            client,
            tenant_id=tenant_id,
            flow_id=flow_id or None,
            flow_version=flow_version or None,
            status=status or None,
            limit=limit,
        )
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Visibility list failed: {exc}",
        ) from exc

    items = [
        RunListItem(
            workflow_id=row.workflow_id,
            run_id=row.run_id,
            workflow_type=row.workflow_type,
            status=row.status,
            start_time=row.start_time,
            close_time=row.close_time,
            task_queue=row.task_queue,
            tenant_id=row.tenant_id,
            flow_id=row.flow_id,
            flow_version=row.flow_version,
            source="visibility",
        )
        for row in rows
    ]
    return {
        "items": items,
        "query": {
            "tenant_id": tenant_id,
            "flow_id": flow_id,
            "flow_version": flow_version,
            "status": status,
            "limit": limit,
        },
        "consistency_note": _LIST_CONSISTENCY_NOTE,
    }


@router.get("/{workflow_id}")
async def get_run(
    workflow_id: str,
    run_id: str | None = Query(default=None, max_length=200),
) -> RunDetail:
    """Authoritative run detail via DescribeWorkflowExecution (not Visibility)."""
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
        row = await describe_flowforge_run(
            client,
            workflow_id=workflow_id,
            run_id=run_id,
        )
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RPCError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Run not found: {workflow_id}",
        ) from exc
    except Exception as exc:
        message = str(exc).lower()
        if "not found" in message or "unknown" in message:
            raise HTTPException(
                status_code=404,
                detail=f"Run not found: {workflow_id}",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail=f"Describe failed: {exc}",
        ) from exc

    return RunDetail(
        workflow_id=row.workflow_id,
        run_id=row.run_id,
        workflow_type=row.workflow_type,
        status=row.status,
        start_time=row.start_time,
        close_time=row.close_time,
        task_queue=row.task_queue,
        history_length=row.history_length,
        tenant_id=row.tenant_id,
        flow_id=row.flow_id,
        flow_version=row.flow_version,
        search_attributes=row.search_attributes,
        source="describe",
    )


@router.post("/{workflow_id}/cancel")
def cancel_run(
    principal: RequireOperateRun,
    workflow_id: str = Path(min_length=1, max_length=200),
    body: CancelRunBody | None = None,
) -> dict[str, Any]:
    """
    Cancel a run (Operator).

    I1 authz gate only — Temporal cancel wiring lands with Runs/ops stories (F2).
    """
    reason = body.reason if body is not None else None
    return {
        "status": "cancel_accepted",
        "workflow_id": workflow_id,
        "actor": principal.user_id,
        "reason": reason,
    }
