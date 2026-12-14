"""Postgres helpers for human_task inbox projection (worker Activities)."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

DEFAULT_DATABASE_URL = "postgresql+psycopg://flowforge:flowforge@127.0.0.1:5432/flowforge"


class Base(DeclarativeBase):
    pass


class HumanTaskRow(Base):
    __tablename__ = "human_tasks"
    __table_args__ = (
        UniqueConstraint(
            "workflow_id", "node_id", name="uq_human_tasks_workflow_node"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False)
    workflow_id: Mapped[str] = mapped_column(String(200), nullable=False)
    run_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    flow_id: Mapped[str] = mapped_column(String(64), nullable=False)
    flow_version: Mapped[str] = mapped_column(String(32), nullable=False)
    node_id: Mapped[str] = mapped_column(String(128), nullable=False)
    label: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    assignees: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    decision: Mapped[ApprovalDecisionRow | None] = relationship(
        back_populates="human_task",
        cascade="all, delete-orphan",
        uselist=False,
    )


class ApprovalDecisionRow(Base):
    __tablename__ = "approval_decisions"
    __table_args__ = (
        UniqueConstraint("human_task_id", name="uq_approval_decisions_human_task"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    human_task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("human_tasks.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_id: Mapped[str] = mapped_column(String(255), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    update_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    human_task: Mapped[HumanTaskRow] = relationship(back_populates="decision")


_engine = None
_SessionLocal: sessionmaker[Session] | None = None


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def _session() -> Session:
    global _engine, _SessionLocal
    if _SessionLocal is None:
        _engine = create_engine(database_url(), pool_pre_ping=True)
        _SessionLocal = sessionmaker(bind=_engine, autocommit=False, autoflush=False)
    return _SessionLocal()


def create_open_task(params: dict[str, Any]) -> dict[str, Any]:
    """
    Insert (or return existing) open inbox projection for workflow_id+node_id.

    Idempotent on (workflow_id, node_id) so Activity retries are safe.
    """
    workflow_id = str(params["workflow_id"])
    node_id = str(params["node_id"])
    assignees = params.get("assignees") or []
    if not isinstance(assignees, list):
        assignees = []

    with _session() as db:
        existing = db.scalar(
            select(HumanTaskRow).where(
                HumanTaskRow.workflow_id == workflow_id,
                HumanTaskRow.node_id == node_id,
            )
        )
        if existing is not None:
            return _task_dict(existing)

        row = HumanTaskRow(
            tenant_id=str(params.get("tenant_id") or ""),
            workflow_id=workflow_id,
            run_id=str(params["run_id"]) if params.get("run_id") else None,
            flow_id=str(params.get("flow_id") or ""),
            flow_version=str(params.get("flow_version") or ""),
            node_id=node_id,
            label=str(params["label"]) if params.get("label") else None,
            status="open",
            assignees=[str(a) for a in assignees],
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return _task_dict(row)


def complete_task(params: dict[str, Any]) -> dict[str, Any]:
    """
    Mark task completed and write audit decision.

    Idempotent: repeating the same completion returns the existing audit row.
    """
    task_id = uuid.UUID(str(params["task_id"]))
    actor_id = str(params.get("actor_id") or "").strip()
    decision = str(params.get("decision") or "").strip().lower()
    note = params.get("note")
    update_id = params.get("update_id")
    if not actor_id:
        raise ValueError("actor_id is required")
    if decision not in {"approve", "reject"}:
        raise ValueError("decision must be approve or reject")

    with _session() as db:
        row = db.get(HumanTaskRow, task_id)
        if row is None:
            raise ValueError(f"human_task {task_id} not found")

        if row.status == "completed" and row.decision is not None:
            return {
                "task": _task_dict(row),
                "decision": _decision_dict(row.decision),
                "idempotent": True,
            }

        now = datetime.now(timezone.utc)
        row.status = "completed"
        row.completed_at = now
        audit = ApprovalDecisionRow(
            human_task_id=row.id,
            actor_id=actor_id,
            decision=decision,
            note=str(note) if note is not None else None,
            update_id=str(update_id) if update_id else None,
            decided_at=now,
        )
        db.add(audit)
        db.commit()
        db.refresh(row)
        db.refresh(audit)
        return {
            "task": _task_dict(row),
            "decision": _decision_dict(audit),
            "idempotent": False,
        }


def _task_dict(row: HumanTaskRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "tenant_id": row.tenant_id,
        "workflow_id": row.workflow_id,
        "run_id": row.run_id,
        "flow_id": row.flow_id,
        "flow_version": row.flow_version,
        "node_id": row.node_id,
        "label": row.label,
        "status": row.status,
        "assignees": list(row.assignees or []),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
    }


def _decision_dict(row: ApprovalDecisionRow) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "human_task_id": str(row.human_task_id),
        "actor_id": row.actor_id,
        "decision": row.decision,
        "note": row.note,
        "update_id": row.update_id,
        "decided_at": row.decided_at.isoformat() if row.decided_at else None,
    }
