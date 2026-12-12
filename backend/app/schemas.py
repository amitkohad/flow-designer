"""Pydantic request/response models for Flow drafts, publish, and runs."""

from __future__ import annotations

import uuid
from datetime import datetime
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


class PublishBody(BaseModel):
    changelog: str | None = None


class FlowVersionOut(BaseModel):
    id: uuid.UUID
    flow_id: uuid.UUID
    version: int
    ir: dict[str, Any]
    content_hash: str
    changelog: str | None
    published_at: datetime

    model_config = {"from_attributes": True}


class StartPublishedRunBody(BaseModel):
    workflow_id: str | None = Field(default=None, max_length=200)
    inputs: dict[str, Any] = Field(default_factory=dict)
