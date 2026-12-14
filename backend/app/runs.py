"""Run operate endpoints gated by Operator role (I1). Full cancel UX is later."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Path
from pydantic import BaseModel, Field

from app.authz import RequireOperateRun

router = APIRouter(prefix="/api/runs", tags=["runs"])


class CancelRunBody(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


@router.post("/{workflow_id}/cancel")
def cancel_run(
    principal: RequireOperateRun,
    workflow_id: str = Path(min_length=1, max_length=200),
    body: CancelRunBody | None = None,
) -> dict[str, Any]:
    """
    Cancel a run (Operator).

    I1 authz gate only — Temporal cancel wiring lands with Runs/ops stories.
    """
    reason = body.reason if body is not None else None
    return {
        "status": "cancel_accepted",
        "workflow_id": workflow_id,
        "actor": principal.user_id,
        "reason": reason,
    }
