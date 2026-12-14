"""Approvals decision gate (I1 RBAC). Full Update/inbox projection is Epic D."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.authz import RequireApprove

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


class DecisionOut(BaseModel):
    status: Literal["accepted"]
    task_id: str
    decision: Literal["approve", "reject"]
    actor: str
    note: str | None = None


@router.post("/decisions", response_model=DecisionOut)
def submit_decision(
    body: DecisionBody,
    principal: RequireApprove,
) -> dict[str, Any]:
    """
    Submit an approval decision.

    I1: enforces Approver role (403 when missing). Epic D wires Temporal Update.
    """
    return {
        "status": "accepted",
        "task_id": body.task_id,
        "decision": body.decision,
        "actor": principal.user_id,
        "note": body.note,
    }
