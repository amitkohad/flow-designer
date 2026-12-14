"""Flow draft CRUD, Flows home, publish gate, Run now, webhook, history (B1–B3, I2)."""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from flowforge_ir import IrValidationError, compile_draft_to_ir
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit import ACTION_PUBLISH, record_audit
from app.authz import RequireEditDraft, RequireOperateRun, RequirePublish
from app.db import get_db
from app.models import Flow, FlowVersion, WebhookTrigger
from app.run_start import start_pinned_run
from app.schemas import (
    ConfigureWebhookBody,
    DraftGraphUpdate,
    FlowCreate,
    FlowDraftOut,
    FlowListItem,
    FlowVersionHistoryItem,
    FlowVersionOut,
    PublishBody,
    RunNowBody,
    StartPublishedRunBody,
    WebhookTriggerOut,
)

router = APIRouter(prefix="/api/flows", tags=["flows"])

EMPTY_DRAFT: dict = {"nodes": [], "edges": [], "meta": {"schema": "flowforge.graph.v0"}}


def _latest_version_number(db: Session, flow_id: uuid.UUID) -> int | None:
    return db.scalar(
        select(func.max(FlowVersion.version)).where(FlowVersion.flow_id == flow_id)
    )


def _require_flow(
    db: Session, flow_id: uuid.UUID, tenant_id: str | None = None
) -> Flow:
    """Load a flow; when tenant_id is set, cross-tenant ids look like not found."""
    flow = db.get(Flow, flow_id)
    if flow is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flow not found")
    if tenant_id is not None and flow.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flow not found")
    return flow


def _flow_draft_out(db: Session, flow: Flow) -> FlowDraftOut:
    return FlowDraftOut(
        id=flow.id,
        tenant_id=flow.tenant_id,
        name=flow.name,
        description=flow.description,
        draft_graph=flow.draft_graph,
        latest_version=_latest_version_number(db, flow.id),
    )


def _webhook_out(row: WebhookTrigger) -> WebhookTriggerOut:
    return WebhookTriggerOut(
        flow_id=row.flow_id,
        flow_version=row.flow_version,
        token=row.token,
        path=f"/api/webhooks/{row.token}",
        enabled=row.enabled,
        created_at=row.created_at,
    )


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
def create_flow(
    body: FlowCreate,
    _principal: RequireEditDraft,
    db: Session = Depends(get_db),
) -> FlowDraftOut:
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
    return _flow_draft_out(db, flow)


@router.get("/{flow_id}", response_model=FlowDraftOut)
def get_flow(
    flow_id: uuid.UUID,
    tenant_id: str = Query(min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> FlowDraftOut:
    flow = _require_flow(db, flow_id, tenant_id)
    return _flow_draft_out(db, flow)


@router.put("/{flow_id}/draft", response_model=FlowDraftOut)
def save_draft(
    flow_id: uuid.UUID,
    body: DraftGraphUpdate,
    _principal: RequireEditDraft,
    tenant_id: str = Query(min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> FlowDraftOut:
    flow = _require_flow(db, flow_id, tenant_id)
    # Assign a copy so JSONB mutations are detected as changed.
    flow.draft_graph = dict(body.draft_graph)
    db.add(flow)
    db.commit()
    db.refresh(flow)
    return _flow_draft_out(db, flow)


@router.post(
    "/{flow_id}/publish",
    response_model=FlowVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def publish_flow(
    flow_id: uuid.UUID,
    principal: RequirePublish,
    body: PublishBody | None = None,
    tenant_id: str = Query(min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> FlowVersion:
    """
    Validate draft as linear IR and persist an immutable FlowVersion (T013).

    Writes a publish audit event (I2 / T003). Full Epic H publish UX stays minimal.
    """
    flow = _require_flow(db, flow_id, tenant_id)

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
        published_by=principal.user_id,
    )
    db.add(version)
    record_audit(
        db,
        tenant_id=flow.tenant_id,
        action=ACTION_PUBLISH,
        actor=principal.user_id,
        flow_id=flow.id,
        resource_type="flow_version",
        resource_id=str(version_number),
        detail={"changelog": changelog, "content_hash": content_hash},
    )
    db.commit()
    db.refresh(version)
    return version


@router.get("/{flow_id}/versions", response_model=list[FlowVersionHistoryItem])
def list_flow_versions(
    flow_id: uuid.UUID,
    tenant_id: str = Query(min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> list[FlowVersionHistoryItem]:
    """Version history: prior flow_versions with changelog + actor (I2 / US2)."""
    _require_flow(db, flow_id, tenant_id)
    rows = db.scalars(
        select(FlowVersion)
        .where(FlowVersion.flow_id == flow_id)
        .order_by(FlowVersion.version.desc())
    ).all()
    return [
        FlowVersionHistoryItem(
            version=row.version,
            changelog=row.changelog,
            published_by=row.published_by,
            published_at=row.published_at,
            content_hash=row.content_hash,
        )
        for row in rows
    ]


@router.get("/{flow_id}/versions/{version}", response_model=FlowVersionOut)
def get_flow_version(
    flow_id: uuid.UUID,
    version: int,
    tenant_id: str = Query(min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> FlowVersion:
    _require_flow(db, flow_id, tenant_id)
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
    _principal: RequireOperateRun,
    body: StartPublishedRunBody | None = None,
    tenant_id: str = Query(min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Start FlowforgeFlow pinned to an immutable published version (B2 AC2)."""
    flow = _require_flow(db, flow_id, tenant_id)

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

    run_body = body or StartPublishedRunBody()
    return await start_pinned_run(
        db,
        flow=flow,
        version_row=row,
        inputs=run_body.inputs,
        workflow_id=run_body.workflow_id,
        trigger="api",
    )


@router.post(
    "/{flow_id}/run-now",
    status_code=status.HTTP_201_CREATED,
)
async def run_now(
    flow_id: uuid.UUID,
    _principal: RequireOperateRun,
    body: RunNowBody | None = None,
    tenant_id: str = Query(min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Manual Run now (US3 / T014): start the latest published version with inputs.
    """
    flow = _require_flow(db, flow_id, tenant_id)

    latest = db.scalar(
        select(FlowVersion)
        .where(FlowVersion.flow_id == flow_id)
        .order_by(FlowVersion.version.desc())
        .limit(1)
    )
    if latest is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Flow has no published version; publish before Run now",
        )

    run_body = body or RunNowBody()
    return await start_pinned_run(
        db,
        flow=flow,
        version_row=latest,
        inputs=run_body.inputs,
        workflow_id=run_body.workflow_id,
        trigger="run_now",
    )


@router.get("/{flow_id}/triggers/webhook", response_model=WebhookTriggerOut)
def get_webhook_trigger(
    flow_id: uuid.UUID,
    tenant_id: str = Query(min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> WebhookTriggerOut:
    _require_flow(db, flow_id, tenant_id)
    row = db.scalar(select(WebhookTrigger).where(WebhookTrigger.flow_id == flow_id))
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not configured"
        )
    return _webhook_out(row)


@router.put("/{flow_id}/triggers/webhook", response_model=WebhookTriggerOut)
def configure_webhook_trigger(
    flow_id: uuid.UUID,
    body: ConfigureWebhookBody | None = None,
    tenant_id: str = Query(min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> WebhookTriggerOut:
    """
    Configure (or update) an inbound webhook pinned to a published flow_version.
    """
    _require_flow(db, flow_id, tenant_id)

    cfg = body or ConfigureWebhookBody()
    if cfg.flow_version is not None:
        version_number = cfg.flow_version
        version_row = db.scalar(
            select(FlowVersion).where(
                FlowVersion.flow_id == flow_id,
                FlowVersion.version == version_number,
            )
        )
        if version_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Flow version not found",
            )
    else:
        version_row = db.scalar(
            select(FlowVersion)
            .where(FlowVersion.flow_id == flow_id)
            .order_by(FlowVersion.version.desc())
            .limit(1)
        )
        if version_row is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Flow has no published version; publish before configuring webhook",
            )
        version_number = version_row.version

    row = db.scalar(select(WebhookTrigger).where(WebhookTrigger.flow_id == flow_id))
    if row is None:
        row = WebhookTrigger(
            flow_id=flow_id,
            flow_version=version_number,
            token=secrets.token_urlsafe(24),
            enabled=True,
        )
        db.add(row)
    else:
        row.flow_version = version_number
        row.enabled = True
        if cfg.rotate_token:
            row.token = secrets.token_urlsafe(24)

    db.commit()
    db.refresh(row)
    return _webhook_out(row)
