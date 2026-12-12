"""Public inbound webhook endpoint → StartWorkflow for pinned flow_version (B3)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Flow, FlowVersion, WebhookTrigger
from app.run_start import start_pinned_run
from app.schemas import WebhookInboundBody

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/{token}", status_code=status.HTTP_201_CREATED)
async def inbound_webhook(
    token: str,
    body: WebhookInboundBody | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    HTTP POST hits platform webhook → start a run for the configured flow_version.
    """
    trigger = db.scalar(select(WebhookTrigger).where(WebhookTrigger.token == token))
    if trigger is None or not trigger.enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found"
        )

    flow = db.get(Flow, trigger.flow_id)
    if flow is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Flow not found"
        )

    version_row = db.scalar(
        select(FlowVersion).where(
            FlowVersion.flow_id == trigger.flow_id,
            FlowVersion.version == trigger.flow_version,
        )
    )
    if version_row is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Configured flow_version no longer exists",
        )

    inbound = body or WebhookInboundBody()
    # Allow raw body inputs, or treat whole JSON as inputs when nested under "inputs".
    inputs = inbound.inputs
    return await start_pinned_run(
        db,
        flow=flow,
        version_row=version_row,
        inputs=inputs,
        trigger="webhook",
    )
