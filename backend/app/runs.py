"""Runs browser BFF — Visibility list, Describe+history timeline, Cancel/Terminate."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Path, Query
from flowforge_temporal import (
    TemporalConfigError,
    build_run_timeline,
    cancel_flowforge_run,
    connect_temporal_client,
    describe_flowforge_run,
    fetch_workflow_history,
    list_flowforge_runs,
    load_temporal_config,
    terminate_flowforge_run,
)
from temporalio.client import WorkflowExecutionStatus
from temporalio.service import RPCError

from app.authz import RequireOperateRun
from app.schemas import (
    CancelRunBody,
    HistoryEventOut,
    RunActionResult,
    RunDetail,
    RunListItem,
    TerminateRunBody,
    TimelineStepOut,
)

router = APIRouter(prefix="/api/runs", tags=["runs"])

_LIST_CONSISTENCY_NOTE = (
    "Runs list is backed by Temporal Visibility and is eventually consistent — "
    "it may lag briefly after start or status changes. Open a run for "
    "authoritative Describe state. Search Attributes carry only opaque ids "
    "(TenantId, FlowId, FlowVersion) — never secrets or PII."
)

_OPEN_STATUSES = {
    WorkflowExecutionStatus.RUNNING.name,
    WorkflowExecutionStatus.PAUSED.name if hasattr(WorkflowExecutionStatus, "PAUSED") else "PAUSED",
}


def _is_open(status: str | None) -> bool:
    if not status:
        return False
    return status.upper() in {s.upper() for s in _OPEN_STATUSES} or status.upper() == "RUNNING"


async def _maybe_result_steps(client: Any, workflow_id: str, run_id: str | None) -> list[dict[str, Any]] | None:
    """If the run already closed, pull interpreter `steps` from the workflow result."""
    handle = client.get_workflow_handle(workflow_id, run_id=run_id)
    try:
        desc = await handle.describe()
        if desc.status in {
            WorkflowExecutionStatus.RUNNING,
            getattr(WorkflowExecutionStatus, "PAUSED", WorkflowExecutionStatus.RUNNING),
        }:
            return None
        result = await asyncio.wait_for(handle.result(), timeout=2.0)
    except Exception:  # noqa: BLE001 — open runs / missing result are fine
        return None
    if isinstance(result, dict):
        steps = result.get("steps")
        if isinstance(steps, list):
            return [s for s in steps if isinstance(s, dict)]
    return None


def _timeline_out(timeline: Any) -> tuple[list[TimelineStepOut], list[HistoryEventOut], list[str], str]:
    steps = [
        TimelineStepOut(
            id=s.id,
            kind=s.kind,
            title=s.title,
            status=s.status,
            started_at=s.started_at,
            completed_at=s.completed_at,
            parallel_group=s.parallel_group,
            activity_name=s.activity_name,
            activity_id=s.activity_id,
            error=s.error,
            detail=s.detail,
            event_ids=list(s.event_ids),
        )
        for s in timeline.steps
    ]
    events = [
        HistoryEventOut(
            event_id=e.event_id,
            event_type=e.event_type,
            event_time=e.event_time,
            summary=e.summary,
        )
        for e in timeline.history_events
    ]
    return steps, events, list(timeline.parallel_groups), timeline.source


@router.get("")
async def list_runs(
    tenant_id: str = Query(default="acme", min_length=1, max_length=128),
    flow_id: str | None = Query(default=None, max_length=200),
    flow_version: str | None = Query(default=None, max_length=64),
    status: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict:
    """List runs via Temporal Visibility List Filters (eventually consistent)."""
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
    """Authoritative detail: Describe + history timeline + event slice (F2)."""
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
        row = await describe_flowforge_run(
            client,
            workflow_id=workflow_id,
            run_id=run_id,
        )
        history = await fetch_workflow_history(
            client,
            workflow_id=workflow_id,
            run_id=run_id or row.run_id,
        )
        result_steps = await _maybe_result_steps(
            client, workflow_id, run_id or row.run_id
        )
        timeline = build_run_timeline(history, result_steps=result_steps)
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
            detail=f"Describe/history failed: {exc}",
        ) from exc

    steps, events, groups, timeline_source = _timeline_out(timeline)
    open_run = _is_open(row.status)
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
        timeline=steps,
        timeline_source=timeline_source,
        parallel_groups=groups,
        history_events=events,
        can_cancel=open_run,
        can_terminate=open_run,
    )


@router.post("/{workflow_id}/cancel")
async def cancel_run(
    principal: RequireOperateRun,
    workflow_id: str = Path(min_length=1, max_length=200),
    body: CancelRunBody | None = None,
) -> RunActionResult:
    """Cancel a stuck/open run (Operator) via Temporal CancelWorkflowExecution."""
    reason = body.reason if body is not None else None
    run_id = body.run_id if body is not None else None
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
        await cancel_flowforge_run(
            client,
            workflow_id=workflow_id,
            run_id=run_id,
            reason=reason or "",
        )
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RPCError as exc:
        raise HTTPException(status_code=404, detail=f"Run not found: {workflow_id}") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Cancel failed: {exc}") from exc

    return RunActionResult(
        status="cancel_accepted",
        workflow_id=workflow_id,
        run_id=run_id,
        actor=principal.user_id,
        reason=reason,
        action="cancel",
    )


@router.post("/{workflow_id}/terminate")
async def terminate_run(
    principal: RequireOperateRun,
    workflow_id: str = Path(min_length=1, max_length=200),
    body: TerminateRunBody | None = None,
) -> RunActionResult:
    """Terminate a stuck/open run (Operator) via Temporal TerminateWorkflowExecution."""
    reason = body.reason if body is not None else None
    run_id = body.run_id if body is not None else None
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
        await terminate_flowforge_run(
            client,
            workflow_id=workflow_id,
            run_id=run_id,
            reason=reason,
        )
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RPCError as exc:
        raise HTTPException(status_code=404, detail=f"Run not found: {workflow_id}") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Terminate failed: {exc}") from exc

    return RunActionResult(
        status="terminate_accepted",
        workflow_id=workflow_id,
        run_id=run_id,
        actor=principal.user_id,
        reason=reason,
        action="terminate",
    )
