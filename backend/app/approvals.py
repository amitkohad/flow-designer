"""Approvals inbox (D1) + decision gate RBAC (I1) + approval audit (I2)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.audit import ACTION_APPROVAL, record_audit
from app.authz import RequireApprove
from app.db import get_db
from app.models import HumanTask
from app.schemas import HumanTaskOut

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


class DecisionBody(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=4000)
    task_id: str = Field(
        default="demo-approve-vendor",
        min_length=1,
        max_length=128,
        description="Inbox task id (Epic D projection); demo id allowed for RBAC stubs.",
    )
    tenant_id: str = Field(default="acme", min_length=1, max_length=128)
    flow_id: str | None = Field(default=None, max_length=64)


class DecisionOut(BaseModel):
    status: Literal["accepted"]
    task_id: str
    decision: Literal["approve", "reject"]
    actor: str
    note: str | None = None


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


@router.post("/decisions", response_model=DecisionOut)
def submit_decision(
    body: DecisionBody,
    principal: RequireApprove,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Submit an approval decision.

    I1: Approver role required. I2: writes audit who/when. D2 wires Temporal Update.
    """
    flow_uuid = None
    if body.flow_id:
        try:
            flow_uuid = uuid.UUID(body.flow_id)
        except ValueError:
            flow_uuid = None

    record_audit(
        db,
        tenant_id=body.tenant_id,
        action=ACTION_APPROVAL,
        actor=principal.user_id,
        flow_id=flow_uuid,
        resource_type="approval_task",
        resource_id=body.task_id,
        detail={"decision": body.decision, "note": body.note},
    )
    db.commit()

    return {
        "status": "accepted",
        "task_id": body.task_id,
        "decision": body.decision,
        "actor": principal.user_id,
        "note": body.note,
    }
