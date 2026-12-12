"""Pydantic request/response models for Flow draft persistence (A3)."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field


class FlowCreate(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    draft_graph: dict[str, Any] = Field(default_factory=dict)


class DraftGraphUpdate(BaseModel):
    draft_graph: dict[str, Any]


class FlowDraftOut(BaseModel):
    id: uuid.UUID
    tenant_id: str
    name: str
    description: str | None
    draft_graph: dict[str, Any]

    model_config = {"from_attributes": True}
