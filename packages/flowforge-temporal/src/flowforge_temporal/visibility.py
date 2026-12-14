"""Visibility list filters + Describe helpers for Flowforge runs.

List queries are eventually consistent. Describe is authoritative.
Never put secrets or PII in Search Attributes used by these filters.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from temporalio.client import (
    Client,
    WorkflowExecution,
    WorkflowExecutionDescription,
    WorkflowExecutionStatus,
)
from temporalio.common import SearchAttributeKey

from flowforge_temporal.search_attributes import (
    FLOW_ID_KEY,
    FLOW_VERSION_KEY,
    TENANT_ID_KEY,
)

# Visibility List Filter status tokens (Temporal docs / CLI).
_STATUS_QUERY_TOKENS: dict[str, str] = {
    "running": "Running",
    "completed": "Completed",
    "failed": "Failed",
    "canceled": "Canceled",
    "cancelled": "Canceled",
    "terminated": "Terminated",
    "continued_as_new": "ContinuedAsNew",
    "continuedasnew": "ContinuedAsNew",
    "timed_out": "TimedOut",
    "timedout": "TimedOut",
    "paused": "Paused",
}


def quote_list_filter_value(value: str) -> str:
    """Quote a Keyword SA / filter value for a Visibility List Filter."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def build_runs_list_query(
    *,
    tenant_id: str | None = None,
    flow_id: str | None = None,
    flow_version: str | None = None,
    status: str | None = None,
) -> str | None:
    """
    Build a Visibility List Filter from opaque identifiers only.

    Returns None when no clauses are set (caller may list broadly or require filters).
    """
    clauses: list[str] = []
    if tenant_id:
        clauses.append(f"TenantId = {quote_list_filter_value(tenant_id)}")
    if flow_id:
        clauses.append(f"FlowId = {quote_list_filter_value(flow_id)}")
    if flow_version:
        clauses.append(f"FlowVersion = {quote_list_filter_value(flow_version)}")
    if status:
        token = _STATUS_QUERY_TOKENS.get(status.strip().lower())
        if token is None:
            raise ValueError(
                f"Unsupported ExecutionStatus filter {status!r}; "
                f"use one of: {', '.join(sorted(set(_STATUS_QUERY_TOKENS.values())))}"
            )
        clauses.append(f"ExecutionStatus = {quote_list_filter_value(token)}")
    if not clauses:
        return None
    return " AND ".join(clauses)


def _sa_value(
    execution: WorkflowExecution | WorkflowExecutionDescription,
    key: SearchAttributeKey,
) -> str | None:
    typed = execution.typed_search_attributes
    if typed is None:
        return None
    value = typed.get(key)
    if value is None:
        return None
    return str(value)


def status_name(status: WorkflowExecutionStatus | None) -> str | None:
    if status is None:
        return None
    return status.name


@dataclass(frozen=True)
class RunListRow:
    """DTO projected from a Visibility WorkflowExecution (eventually consistent)."""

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
    source: str = "visibility"


def execution_to_run_row(execution: WorkflowExecution) -> RunListRow:
    return RunListRow(
        workflow_id=execution.id,
        run_id=execution.run_id,
        workflow_type=execution.workflow_type,
        status=status_name(execution.status),
        start_time=execution.start_time,
        close_time=execution.close_time,
        task_queue=execution.task_queue,
        tenant_id=_sa_value(execution, TENANT_ID_KEY),
        flow_id=_sa_value(execution, FLOW_ID_KEY),
        flow_version=_sa_value(execution, FLOW_VERSION_KEY),
        source="visibility",
    )


@dataclass(frozen=True)
class RunDescribeRow:
    """Authoritative run snapshot from DescribeWorkflowExecution."""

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
    source: str = "describe"


def describe_to_run_row(desc: WorkflowExecutionDescription) -> RunDescribeRow:
    sa: dict[str, str] = {}
    typed = desc.typed_search_attributes
    if typed is not None:
        for key in (TENANT_ID_KEY, FLOW_ID_KEY, FLOW_VERSION_KEY):
            value = typed.get(key)
            if value is not None:
                sa[key.name] = str(value)
    return RunDescribeRow(
        workflow_id=desc.id,
        run_id=desc.run_id,
        workflow_type=desc.workflow_type,
        status=status_name(desc.status),
        start_time=desc.start_time,
        close_time=desc.close_time,
        task_queue=desc.task_queue,
        history_length=desc.history_length,
        tenant_id=sa.get("TenantId"),
        flow_id=sa.get("FlowId"),
        flow_version=sa.get("FlowVersion"),
        search_attributes=sa,
        source="describe",
    )


async def list_flowforge_runs(
    client: Client,
    *,
    tenant_id: str | None = None,
    flow_id: str | None = None,
    flow_version: str | None = None,
    status: str | None = None,
    limit: int = 50,
) -> list[RunListRow]:
    """List runs via Temporal Visibility (eventually consistent)."""
    query = build_runs_list_query(
        tenant_id=tenant_id,
        flow_id=flow_id,
        flow_version=flow_version,
        status=status,
    )
    rows: list[RunListRow] = []
    async for execution in client.list_workflows(query=query, limit=limit):
        rows.append(execution_to_run_row(execution))
    return rows


async def describe_flowforge_run(
    client: Client,
    *,
    workflow_id: str,
    run_id: str | None = None,
) -> RunDescribeRow:
    """Describe a run for authoritative state (not Visibility)."""
    handle = client.get_workflow_handle(workflow_id, run_id=run_id)
    desc = await handle.describe()
    return describe_to_run_row(desc)
