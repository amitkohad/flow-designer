"""Flow draft CRUD, Flows home list/search (B1), publish gate (B2), version-pinned runs."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from flowforge_ir import IrValidationError, compile_draft_to_ir
from flowforge_temporal import (
    TemporalConfigError,
    connect_temporal_client,
    load_temporal_config,
)
from flowforge_temporal.start import start_flowforge_flow
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Flow, FlowVersion
from app.schemas import (
    DraftGraphUpdate,
    FlowCreate,
    FlowDraftOut,
    FlowListItem,
    FlowVersionOut,
    PublishBody,
    StartPublishedRunBody,
)

router = APIRouter(prefix="/api/flows", tags=["flows"])

EMPTY_DRAFT: dict = {"nodes": [], "edges": [], "meta": {"schema": "flowforge.graph.v0"}}


@router.get("", response_model=list[FlowListItem])
def list_flows(
    tenant_id: str = Query(min_length=1, max_length=128),
    q: str | None = Query(default=None, description="Case-insensitive name/description search"),
    status_filter: Literal["all", "draft", "published"] | None = Query(
        default="all",
        alias="status",
        description="Filter by draft vs published version status",
    ),
    db: Session = Depends(get_db),
) -> list[FlowListItem]:
    """List flows for a workspace with optional search and status filter."""
    latest = (
        db.query(
            FlowVersion.flow_id.label("flow_id"),
            func.max(FlowVersion.version).label("latest_version"),
        )
        .group_by(FlowVersion.flow_id)
        .subquery()
    )

    query = (
        db.query(
            Flow,
            latest.c.latest_version,
        )
        .outerjoin(latest, Flow.id == latest.c.flow_id)
        .filter(Flow.tenant_id == tenant_id)
    )

    if q:
        pattern = f"%{q.strip()}%"
        query = query.filter(
            or_(Flow.name.ilike(pattern), Flow.description.ilike(pattern))
        )

    filt = status_filter or "all"
    if filt == "draft":
        query = query.filter(latest.c.latest_version.is_(None))
    elif filt == "published":
        query = query.filter(latest.c.latest_version.is_not(None))

    rows = query.order_by(Flow.updated_at.desc()).all()
    items: list[FlowListItem] = []
    for flow, latest_version in rows:
        items.append(
            FlowListItem(
                id=flow.id,
                tenant_id=flow.tenant_id,
                name=flow.name,
                description=flow.description,
                status="published" if latest_version is not None else "draft",
                latest_version=latest_version,
                updated_at=flow.updated_at,
            )
        )
    return items


@router.post("", response_model=FlowDraftOut, status_code=status.HTTP_201_CREATED)
def create_flow(body: FlowCreate, db: Session = Depends(get_db)) -> Flow:
    draft = body.draft_graph if body.draft_graph else dict(EMPTY_DRAFT)
    flow = Flow(
        tenant_id=body.tenant_id,
        name=body.name,
        description=body.description,
        draft_graph=draft,
    )
    db.add(flow)
    db.commit()
    db.refresh(flow)
    return flow


@router.get("/{flow_id}", response_model=FlowDraftOut)
def get_flow(flow_id: uuid.UUID, db: Session = Depends(get_db)) -> Flow:
    flow = db.get(Flow, flow_id)
    if flow is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flow not found")
    return flow


@router.put("/{flow_id}/draft", response_model=FlowDraftOut)
def save_draft(
    flow_id: uuid.UUID, body: DraftGraphUpdate, db: Session = Depends(get_db)
) -> Flow:
    flow = db.get(Flow, flow_id)
    if flow is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flow not found")
    # Assign a copy so JSONB mutations are detected as changed.
    flow.draft_graph = dict(body.draft_graph)
    db.add(flow)
    db.commit()
    db.refresh(flow)
    return flow


@router.post(
    "/{flow_id}/publish",
    response_model=FlowVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def publish_flow(
    flow_id: uuid.UUID,
    body: PublishBody | None = None,
    db: Session = Depends(get_db),
) -> FlowVersion:
    """
    Validate draft as linear IR and persist an immutable FlowVersion (T013).

    Full Epic H publish UX stays minimal — this is the B2 validation gate.
    """
    flow = db.get(Flow, flow_id)
    if flow is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flow not found")

    try:
        ir = compile_draft_to_ir(flow.draft_graph or {})
    except IrValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": "graph validation failed", "errors": exc.errors},
        ) from exc

    content_hash = hashlib.sha256(
        json.dumps(ir, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    next_version = db.scalar(
        select(func.coalesce(func.max(FlowVersion.version), 0)).where(
            FlowVersion.flow_id == flow_id
        )
    )
    version_number = int(next_version or 0) + 1

    changelog = body.changelog if body is not None else None
    version = FlowVersion(
        flow_id=flow_id,
        version=version_number,
        ir=ir,
        content_hash=content_hash,
        changelog=changelog,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


@router.get("/{flow_id}/versions/{version}", response_model=FlowVersionOut)
def get_flow_version(
    flow_id: uuid.UUID, version: int, db: Session = Depends(get_db)
) -> FlowVersion:
    row = db.scalar(
        select(FlowVersion).where(
            FlowVersion.flow_id == flow_id,
            FlowVersion.version == version,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Flow version not found"
        )
    return row


@router.post(
    "/{flow_id}/versions/{version}/runs",
    status_code=status.HTTP_201_CREATED,
)
async def start_published_run(
    flow_id: uuid.UUID,
    version: int,
    body: StartPublishedRunBody | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Start FlowforgeFlow pinned to an immutable published version (AC2).

    IR is loaded from FlowVersion — callers cannot override published IR.
    """
    flow = db.get(Flow, flow_id)
    if flow is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flow not found")

    row = db.scalar(
        select(FlowVersion).where(
            FlowVersion.flow_id == flow_id,
            FlowVersion.version == version,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Flow version not found"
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

    run_body = body or StartPublishedRunBody()
    workflow_id = (
        run_body.workflow_id or f"flow-{flow_id}-v{version}-{uuid.uuid4().hex[:12]}"
    )
    ir_payload = dict(row.ir)
    if run_body.inputs:
        ir_payload = {**ir_payload, "inputs": run_body.inputs}

    try:
        handle = await start_flowforge_flow(
            client,
            task_queue=cfg.task_queue,
            workflow_id=workflow_id,
            tenant_id=flow.tenant_id,
            flow_id=str(flow_id),
            flow_version=str(version),
            ir=ir_payload,
            memo={"flow_version_id": str(row.id), "content_hash": row.content_hash},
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
        "content_hash": row.content_hash,
        "search_attributes": {
            "TenantId": flow.tenant_id,
            "FlowId": str(flow_id),
            "FlowVersion": str(version),
        },
        "fairness_key": flow.tenant_id,
    }
