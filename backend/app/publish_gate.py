"""
H1 — Immutable FlowVersion persist + graph validation gate (010 T001/T003).

Publish always INSERTs a new FlowVersion row. Existing rows are never updated;
in-flight runs keep the IR they pinned at start (constitution V).
"""

from __future__ import annotations

import copy
import uuid

from flowforge_ir import compile_draft_to_ir, content_hash_for_ir
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.models import Flow, FlowVersion


class FlowVersionImmutabilityError(RuntimeError):
    """Raised when application code attempts to mutate a published FlowVersion."""


@event.listens_for(FlowVersion, "before_update")
def _reject_flow_version_update(mapper, connection, target: FlowVersion) -> None:
    raise FlowVersionImmutabilityError(
        "FlowVersion rows are immutable; publish a new version instead of updating "
        f"flow_id={target.flow_id} version={target.version}"
    )


def validate_draft_for_publish(draft_graph: dict) -> dict:
    """
    Compile + validate a draft graph for publish.

    Raises IrValidationError with actionable `.errors` on failure.
    """
    return compile_draft_to_ir(draft_graph or {})


def persist_immutable_flow_version(
    db: Session,
    *,
    flow: Flow,
    ir: dict,
    changelog: str | None = None,
    published_by: str | None = None,
    commit: bool = True,
) -> FlowVersion:
    """
    Persist a new immutable FlowVersion with content hash (FR-001).

    Deep-copies IR so later draft edits cannot alias into the stored row.
    When ``commit`` is False, the caller may attach audit rows in the same txn.
    """
    ir_snapshot = copy.deepcopy(ir)
    content_hash = content_hash_for_ir(ir_snapshot)

    next_version = db.scalar(
        select(func.coalesce(func.max(FlowVersion.version), 0)).where(
            FlowVersion.flow_id == flow.id
        )
    )
    version_number = int(next_version or 0) + 1

    version = FlowVersion(
        flow_id=flow.id,
        version=version_number,
        ir=ir_snapshot,
        content_hash=content_hash,
        changelog=changelog,
        published_by=published_by,
    )
    db.add(version)
    if commit:
        db.commit()
        db.refresh(version)
    else:
        db.flush()
    return version


def publish_flow_version(
    db: Session,
    *,
    flow_id: uuid.UUID,
    changelog: str | None = None,
    published_by: str | None = None,
    commit: bool = True,
    flow: Flow | None = None,
) -> FlowVersion:
    """
    Full publish gate: load flow → validate draft → insert immutable version.

    Caller maps IrValidationError / missing flow to HTTP responses.
    """
    if flow is None:
        flow = db.get(Flow, flow_id)
    if flow is None:
        raise LookupError("Flow not found")

    ir = validate_draft_for_publish(flow.draft_graph or {})
    return persist_immutable_flow_version(
        db,
        flow=flow,
        ir=ir,
        changelog=changelog,
        published_by=published_by,
        commit=commit,
    )
