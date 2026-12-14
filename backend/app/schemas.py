"""Pydantic request/response models for Flow drafts, publish, runs, and triggers."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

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
    latest_version: int | None = None

    model_config = {"from_attributes": True}


class FlowListItem(BaseModel):
    """Flows home row: identity + versioned status for list/search."""

    id: uuid.UUID
    tenant_id: str
    name: str
    description: str | None
    status: Literal["draft", "published"]
    latest_version: int | None
    updated_at: datetime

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
    published_by: str | None = None
    published_at: datetime

    model_config = {"from_attributes": True}


class FlowVersionHistoryItem(BaseModel):
    """Version history row: immutable version + changelog + actor (I2 / US2)."""

    version: int
    changelog: str | None
    published_by: str | None
    published_at: datetime
    content_hash: str


class AuditEventOut(BaseModel):
    id: uuid.UUID
    tenant_id: str
    action: str
    actor: str
    flow_id: uuid.UUID | None
    resource_type: str | None
    resource_id: str | None
    detail: dict[str, Any] | None
    created_at: datetime

    model_config = {"from_attributes": True}


class StartPublishedRunBody(BaseModel):
    workflow_id: str | None = Field(default=None, max_length=200)
    inputs: dict[str, Any] = Field(default_factory=dict)


class RunNowBody(BaseModel):
    """Manual Run now — starts the latest published version with optional inputs."""

    inputs: dict[str, Any] = Field(default_factory=dict)
    workflow_id: str | None = Field(default=None, max_length=200)


class ConfigureWebhookBody(BaseModel):
    """Pin an inbound webhook to a published flow_version (default: latest)."""

    flow_version: int | None = Field(default=None, ge=1)
    rotate_token: bool = False


class WebhookTriggerOut(BaseModel):
    flow_id: uuid.UUID
    flow_version: int
    token: str
    path: str
    enabled: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class WebhookInboundBody(BaseModel):
    """Optional JSON body for webhook-triggered runs (becomes workflow inputs)."""

    inputs: dict[str, Any] = Field(default_factory=dict)


class ConnectorFieldOut(BaseModel):
    key: str
    label: str
    secret: bool
    input: Literal["text", "password", "url"]
    required: bool
    placeholder: str


class ConnectorCatalogItem(BaseModel):
    """MVP pack row for Connectors UI — never includes credential values."""

    type: str
    title: str
    description: str
    activity_name: str
    auth_mode: Literal["credentials", "optional", "none"]
    auth_status: Literal["not_configured", "configured", "not_required"]
    instance_id: uuid.UUID | None = None
    secret_ref: uuid.UUID | None = None
    has_secret: bool = False
    config: dict[str, Any] = Field(default_factory=dict)
    fields: list[ConnectorFieldOut] = Field(default_factory=list)


class ConfigureConnectorBody(BaseModel):
    """Save credentials into the secret store and upsert ConnectorInstance."""

    tenant_id: str = Field(min_length=1, max_length=128)
    credentials: dict[str, str] = Field(default_factory=dict)
    config: dict[str, Any] = Field(default_factory=dict)


class RunListItem(BaseModel):
    """Visibility-backed run row (eventually consistent)."""

    workflow_id: str
    run_id: str
    workflow_type: str
    status: str | None
    start_time: datetime | None
    close_time: datetime | None
    task_queue: str
    tenant_id: str | None
    flow_id: str | None
    flow_version: str | None
    source: Literal["visibility"] = "visibility"


class TimelineStepOut(BaseModel):
    """Debugger timeline row (IR node and/or Activity)."""

    id: str
    kind: str
    title: str
    status: str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    parallel_group: str | None = None
    activity_name: str | None = None
    activity_id: str | None = None
    error: str | None = None
    detail: dict[str, Any] = Field(default_factory=dict)
    event_ids: list[int] = Field(default_factory=list)


class HistoryEventOut(BaseModel):
    event_id: int
    event_type: str
    event_time: datetime | None = None
    summary: dict[str, Any] = Field(default_factory=dict)


class RunDetail(BaseModel):
    """Authoritative run snapshot from Describe + history timeline (F1/F2)."""

    workflow_id: str
    run_id: str
    workflow_type: str
    status: str | None
    start_time: datetime | None
    close_time: datetime | None
    task_queue: str
    history_length: int
    tenant_id: str | None
    flow_id: str | None
    flow_version: str | None
    search_attributes: dict[str, str]
    source: Literal["describe"] = "describe"
    consistency_note: str = (
        "Authoritative state from DescribeWorkflowExecution. "
        "The Runs list is eventually consistent via Visibility."
    )
    timeline: list[TimelineStepOut] = Field(default_factory=list)
    timeline_source: str | None = None
    parallel_groups: list[str] = Field(default_factory=list)
    history_events: list[HistoryEventOut] = Field(default_factory=list)
    can_cancel: bool = False
    can_terminate: bool = False


class CancelRunBody(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    run_id: str | None = Field(default=None, max_length=200)


class TerminateRunBody(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    run_id: str | None = Field(default=None, max_length=200)


class RunActionResult(BaseModel):
    status: str
    workflow_id: str
    run_id: str | None = None
    actor: str
    reason: str | None = None
    action: Literal["cancel", "terminate"]


class ApprovalDecisionOut(BaseModel):
    id: uuid.UUID
    actor_id: str
    decision: str
    note: str | None
    update_id: str | None
    decided_at: datetime

    model_config = {"from_attributes": True}


class HumanTaskOut(BaseModel):
    """Inbox projection row for Approvals list (D1 projection; D2 UI)."""

    id: uuid.UUID
    tenant_id: str
    workflow_id: str
    run_id: str | None
    flow_id: str
    flow_version: str
    node_id: str
    label: str | None
    status: str
    assignees: list[Any]
    created_at: datetime
    completed_at: datetime | None
    decision: ApprovalDecisionOut | None = None

    model_config = {"from_attributes": True}


class ScheduleCreateBody(BaseModel):
    """Create a Temporal Schedule bound to a published flow_version."""

    name: str = Field(min_length=1, max_length=255)
    tenant_id: str = Field(min_length=1, max_length=128)
    flow_id: uuid.UUID
    flow_version: int = Field(ge=1)
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=64)
    hour: int = Field(default=2, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    overlap: Literal["skip"] = "skip"
    inputs: dict[str, Any] = Field(default_factory=dict)


class SchedulePreviewBody(BaseModel):
    timezone: str = Field(default="Asia/Kolkata", min_length=1, max_length=64)
    hour: int = Field(default=2, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    overlap: Literal["skip"] = "skip"
    count: int = Field(default=5, ge=1, le=20)


class SchedulePreviewOut(BaseModel):
    timezone: str
    hour: int
    minute: int
    overlap: Literal["skip"]
    overlap_policy: str
    next_action_times: list[str]


class ScheduleOut(BaseModel):
    schedule_id: str
    name: str
    tenant_id: str
    flow_id: uuid.UUID
    flow_version: int
    timezone: str
    hour: int
    minute: int
    overlap: Literal["skip"]
    overlap_policy: str
    paused: bool = False
    next_action_times: list[str] = Field(default_factory=list)
    num_actions_skipped_overlap: int | None = None
    running_actions: int | None = None
