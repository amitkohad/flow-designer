"""Minimal Flow draft CRUD for A3 schema verification (full Flows home is later)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Flow
from app.schemas import DraftGraphUpdate, FlowCreate, FlowDraftOut

router = APIRouter(prefix="/api/flows", tags=["flows"])


@router.post("", response_model=FlowDraftOut, status_code=status.HTTP_201_CREATED)
def create_flow(body: FlowCreate, db: Session = Depends(get_db)) -> Flow:
    flow = Flow(
        tenant_id=body.tenant_id,
        name=body.name,
        description=body.description,
        draft_graph=body.draft_graph,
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
