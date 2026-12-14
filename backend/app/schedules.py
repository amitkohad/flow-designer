"""BFF Schedule create/list/pause wrappers around Temporal Schedule APIs (E1 / T001–T003)."""

from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from flowforge_temporal import (
    TemporalConfigError,
    connect_temporal_client,
    create_flowforge_schedule,
    describe_flowforge_schedule,
    list_flowforge_schedules,
    load_temporal_config,
    map_overlap_policy,
    pause_flowforge_schedule,
    preview_daily_fires,
    unpause_flowforge_schedule,
    validate_timezone,
)
from flowforge_temporal.schedules import ScheduleValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.authz import RequireOperateRun
from app.db import get_db
from app.models import Flow, FlowVersion
from app.schemas import (
    ScheduleCreateBody,
    ScheduleOut,
    SchedulePreviewBody,
    SchedulePreviewOut,
)

router = APIRouter(prefix="/api/schedules", tags=["schedules"])

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slug(name: str) -> str:
    base = _SLUG_RE.sub("-", name.strip().lower()).strip("-")
    return (base or "schedule")[:40]


def _http_from_validation(exc: ScheduleValidationError) -> HTTPException:
    code = getattr(
        status, "HTTP_422_UNPROCESSABLE_CONTENT", status.HTTP_422_UNPROCESSABLE_ENTITY
    )
    return HTTPException(status_code=code, detail=str(exc))


def _schedule_out_from_create(
    *,
    schedule_id: str,
    body: ScheduleCreateBody,
    next_action_times: list[str],
    paused: bool = False,
) -> ScheduleOut:
    return ScheduleOut(
        schedule_id=schedule_id,
        name=body.name,
        tenant_id=body.tenant_id,
        flow_id=body.flow_id,
        flow_version=body.flow_version,
        timezone=body.timezone,
        hour=body.hour,
        minute=body.minute,
        overlap=body.overlap,
        overlap_policy=map_overlap_policy(body.overlap).name,
        paused=paused,
        next_action_times=next_action_times,
    )


@router.post("/preview", response_model=SchedulePreviewOut)
def preview_schedule(body: SchedulePreviewBody) -> SchedulePreviewOut:
    """Preview next daily fires for New schedule UI (before Create)."""
    try:
        validate_timezone(body.timezone)
        fires = preview_daily_fires(
            timezone=body.timezone,
            hour=body.hour,
            minute=body.minute,
            count=body.count,
        )
    except ScheduleValidationError as exc:
        raise _http_from_validation(exc) from exc
    return SchedulePreviewOut(
        timezone=body.timezone,
        hour=body.hour,
        minute=body.minute,
        overlap=body.overlap,
        overlap_policy=map_overlap_policy(body.overlap).name,
        next_action_times=[t.isoformat() for t in fires],
    )


@router.get("", response_model=list[ScheduleOut])
async def list_schedules(
    tenant_id: str = Query(min_length=1, max_length=128),
) -> list[ScheduleOut]:
    """List Temporal Schedules for a tenant (Temporal is authority)."""
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Temporal connection failed: {exc}"
        ) from exc

    try:
        raw = await list_flowforge_schedules(client, tenant_id=tenant_id)
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Schedule list failed: {exc}"
        ) from exc

    items: list[ScheduleOut] = []
    for row in raw:
        sa = row.get("search_attributes") or {}
        sid = row["schedule_id"]
        # Enrich from Describe when possible (next fires + note).
        next_times: list[str] = []
        timezone = "UTC"
        overlap_name = "SKIP"
        name = row.get("note") or sid
        hour = 0
        minute = 0
        try:
            detail = await describe_flowforge_schedule(client, sid)
            next_times = list(detail.get("next_action_times") or [])
            timezone = detail.get("timezone") or timezone
            overlap_name = detail.get("overlap") or overlap_name
            if detail.get("note"):
                name = detail["note"]
        except Exception:
            pass
        flow_id_raw = sa.get("FlowId") or ""
        try:
            flow_uuid = uuid.UUID(str(flow_id_raw)) if flow_id_raw else uuid.UUID(int=0)
        except ValueError:
            flow_uuid = uuid.UUID(int=0)
        version_raw = sa.get("FlowVersion") or "0"
        try:
            version_int = int(version_raw)
        except (TypeError, ValueError):
            version_int = 0
        items.append(
            ScheduleOut(
                schedule_id=sid,
                name=name,
                tenant_id=str(sa.get("TenantId") or tenant_id),
                flow_id=flow_uuid,
                flow_version=version_int,
                timezone=timezone,
                hour=hour,
                minute=minute,
                overlap="skip",
                overlap_policy=overlap_name,
                paused=bool(row.get("paused")),
                next_action_times=next_times,
            )
        )
    return items


@router.post("", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED)
async def create_schedule(
    body: ScheduleCreateBody,
    _principal: RequireOperateRun,
    db: Session = Depends(get_db),
) -> ScheduleOut:
    """
    Create a Temporal Schedule for a published flow_version.

    Uses Temporal Schedule APIs with calendar cadence + Skip overlap (no Worker cron).
    """
    try:
        validate_timezone(body.timezone)
        map_overlap_policy(body.overlap)
    except ScheduleValidationError as exc:
        raise _http_from_validation(exc) from exc

    flow = db.get(Flow, body.flow_id)
    if flow is None:
        raise HTTPException(status_code=404, detail="Flow not found")
    if flow.tenant_id != body.tenant_id:
        raise HTTPException(status_code=404, detail="Flow not found for tenant")

    version_row = db.scalar(
        select(FlowVersion).where(
            FlowVersion.flow_id == body.flow_id,
            FlowVersion.version == body.flow_version,
        )
    )
    if version_row is None:
        raise HTTPException(
            status_code=404,
            detail="Flow version not found; publish before creating a schedule",
        )

    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Temporal connection failed: {exc}"
        ) from exc

    schedule_id = f"ff-{_slug(body.name)}-{uuid.uuid4().hex[:10]}"
    workflow_id = f"sched-{schedule_id}"
    ir_payload = {**dict(version_row.ir), "inputs": body.inputs or {}}

    try:
        result = await create_flowforge_schedule(
            client,
            schedule_id=schedule_id,
            task_queue=cfg.task_queue,
            workflow_id=workflow_id,
            tenant_id=flow.tenant_id,
            flow_id=str(flow.id),
            flow_version=str(version_row.version),
            ir=ir_payload,
            timezone=body.timezone,
            hour=body.hour,
            minute=body.minute,
            overlap=body.overlap,
            name=body.name,
        )
    except ScheduleValidationError as exc:
        raise _http_from_validation(exc) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Schedule create failed: {exc}"
        ) from exc

    next_times = [t.isoformat() for t in result.next_action_times]
    if not next_times:
        next_times = [
            t.isoformat()
            for t in preview_daily_fires(
                timezone=body.timezone,
                hour=body.hour,
                minute=body.minute,
                count=5,
            )
        ]

    return _schedule_out_from_create(
        schedule_id=schedule_id,
        body=body,
        next_action_times=next_times,
        paused=result.paused,
    )


@router.get("/{schedule_id}", response_model=ScheduleOut)
async def get_schedule(schedule_id: str) -> ScheduleOut:
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Temporal connection failed: {exc}"
        ) from exc

    try:
        detail = await describe_flowforge_schedule(client, schedule_id)
    except Exception as exc:
        raise HTTPException(
            status_code=404, detail=f"Schedule not found: {exc}"
        ) from exc

    return ScheduleOut(
        schedule_id=detail["schedule_id"],
        name=detail.get("note") or schedule_id,
        tenant_id="",
        flow_id=uuid.UUID(int=0),
        flow_version=0,
        timezone=detail.get("timezone") or "UTC",
        hour=0,
        minute=0,
        overlap="skip",
        overlap_policy=detail.get("overlap") or "SKIP",
        paused=bool(detail.get("paused")),
        next_action_times=list(detail.get("next_action_times") or []),
        num_actions_skipped_overlap=detail.get("num_actions_skipped_overlap"),
        running_actions=detail.get("running_actions"),
    )


@router.post("/{schedule_id}/pause", status_code=status.HTTP_204_NO_CONTENT)
async def pause_schedule(
    schedule_id: str,
    _principal: RequireOperateRun,
) -> None:
    """T001 pause wrapper — UI pause/resume is E2."""
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
        await pause_flowforge_schedule(client, schedule_id)
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Pause failed: {exc}") from exc


@router.post("/{schedule_id}/resume", status_code=status.HTTP_204_NO_CONTENT)
async def resume_schedule(
    schedule_id: str,
    _principal: RequireOperateRun,
) -> None:
    """T001 resume wrapper — UI pause/resume is E2."""
    try:
        cfg = load_temporal_config()
        client = await connect_temporal_client(cfg)
        await unpause_flowforge_schedule(client, schedule_id)
    except TemporalConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Resume failed: {exc}") from exc
