"""Platform audit helpers (I2) — who/when for publish and approval."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent


ACTION_PUBLISH = "publish"
ACTION_APPROVAL = "approval"


def record_audit(
    db: Session,
    *,
    tenant_id: str,
    action: str,
    actor: str,
    flow_id: uuid.UUID | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    detail: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        tenant_id=tenant_id,
        action=action,
        actor=actor,
        flow_id=flow_id,
        resource_type=resource_type,
        resource_id=resource_id,
        detail=detail,
    )
    db.add(event)
    return event
