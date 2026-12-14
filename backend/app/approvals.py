"""Approvals inbox (D1) + Submit → Temporal Update (D2) + audit (I2)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from flowforge_temporal import TemporalConfigError, connect_temporal_client, load_temporal_config
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from temporalio.client import WorkflowUpdateFailedError
from temporalio.service import RPCError

from app.audit import ACTION_APPROVAL, record_audit
from app.authz import RequireApprove
from app.db import get_db
from app.models import HumanTask
from app.schemas import HumanTaskOut

router = APIRouter(prefix="/api/approvals", tags=["approvals"])

APPROVAL_UPDATE_NAME = "submit_approval"
_DEMO_TASK_ID = "demo-approve-vendor"


class DecisionBody(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=4000)
    task_id: str = Field(
        default=_DEMO_TASK_ID,
        min_length=1,
        max_length=128,
        description="Inbox task id (UUID). demo-approve-vendor remains for RBAC stubs.",
    )
    tenant_id: str = Field(default="acme", min_length=1, max_length=128)
    flow_id: str | None = Field(default=None, max_length=64)


class DecisionOut(BaseModel):
    status: Literal["accepted"]
    task_id: str
    decision: Literal["approve", "reject"]
    actor: str
    note: str | None = None
    workflow_id: str | None = None
    update: dict[str, Any] | None = None


@router.get("", response_model=list[HumanTaskOut])
def list_approvals(
    tenant_id: str = Query(min_length=1, max_length=128),
    status: str | None = Query(
        default=None,
        description="Filter by status: open | completed",
    ),
    assignee: str | None = Query(
        default=None,
        description="Optional assignee id that must appear in assignees JSON",
    ),
    db: Session = Depends(get_db),
) -> list[HumanTask]:
    """
    List inbox projection rows for a tenant.

    Workflow remains source of truth via Update; this is the platform projection.
    """
    stmt = (
        select(HumanTask)
        .options(joinedload(HumanTask.decision))
        .where(HumanTask.tenant_id == tenant_id)
        .order_by(HumanTask.created_at.desc())
    )
    if status:
        stmt = stmt.where(HumanTask.status == status)

    rows = list(db.scalars(stmt).unique().all())
    if assignee:
        rows = [r for r in rows if assignee in (r.assignees or [])]
    return rows


@router.get("/{task_id}", response_model=HumanTaskOut)
def get_approval(task_id: str, db: Session = Depends(get_db)) -> HumanTask:
    try:
        tid = uuid.UUID(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="approval not found") from exc

    row = db.scalar(
        select(HumanTask)
        .options(joinedload(HumanTask.decision))
        .where(HumanTask.id == tid)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="approval not found")
    return row


def _record_decision_audit(
    db: Session,
    *,
    body: DecisionBody,
    principal_user_id: str,
    flow_id_fallback: str | None = None,
) -> None:
    flow_uuid = None
    raw_flow = body.flow_id or flow_id_fallback
    if raw_flow:
        try:
            flow_uuid = uuid.UUID(raw_flow)
        except ValueError:
            flow_uuid = None
    record_audit(
        db,
        tenant_id=body.tenant_id,
        action=ACTION_APPROVAL,
        actor=principal_user_id,
        flow_id=flow_uuid,
        resource_type="approval_task",
        resource_id=body.task_id,
        detail={"decision": body.decision, "note": body.note},
    )
    db.commit()


@router.post("/decisions", response_model=DecisionOut)
async def submit_decision(
    body: DecisionBody,
    principal: RequireApprove,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Submit an approval decision.

    Requires Approver role. Real inbox tasks execute Temporal Update
    ``submit_approval``. Always writes an I2 audit event. Demo task id remains
    a no-Temporal stub for RBAC tests.
    """
    if body.task_id == _DEMO_TASK_ID:
        _record_decision_audit(db, body=body, principal_user_id=principal.user_id)
        return {
            "status": "accepted",
            "task_id": body.task_id,
            "decision": body.decision,
            "actor": principal.user_id,
            "note": body.note,
            "workflow_id": None,
            "update": None,
        }

    try:
        tid = uuid.UUID(body.task_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="approval not found") from exc

    task = db.scalar(
        select(HumanTask)
        .options(joinedload(HumanTask.decision))
        .where(HumanTask.id == tid)
    )
    if task is None:
        raise HTTPException(status_code=404, detail="approval not found")
    if task.status != "open":
        raise HTTPException(
            status_code=409,
            detail={
                "message": "approval already completed",
                "task_id": str(task.id),
                "status": task.status,
            },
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

    handle = client.get_workflow_handle(task.workflow_id)
    payload = {
        "decision": body.decision,
        "actor_id": principal.user_id,
        "note": body.note,
    }
    try:
        update_result = await handle.execute_update(
            APPROVAL_UPDATE_NAME,
            payload,
        )
    except WorkflowUpdateFailedError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Temporal Update rejected",
                "reason": str(exc),
                "workflow_id": task.workflow_id,
            },
        ) from exc
    except RPCError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Temporal Update failed",
                "reason": str(exc),
                "workflow_id": task.workflow_id,
            },
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Temporal Update failed: {exc}",
        ) from exc

    audit_body = body.model_copy(
        update={"tenant_id": task.tenant_id or body.tenant_id}
    )
    _record_decision_audit(
        db,
        body=audit_body,
        principal_user_id=principal.user_id,
        flow_id_fallback=task.flow_id,
    )

    return {
        "status": "accepted",
        "task_id": str(task.id),
        "decision": body.decision,
        "actor": principal.user_id,
        "note": body.note,
        "workflow_id": task.workflow_id,
        "update": update_result if isinstance(update_result, dict) else {"raw": update_result},
    }
