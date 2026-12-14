"""Start Flowforge interpreter Workflows with SAs + Fairness (A4)."""

from __future__ import annotations

from typing import Any

from temporalio.client import Client, WorkflowHandle
from temporalio.common import Priority

from flowforge_temporal.search_attributes import run_search_attributes

# Keep workflow type name in sync with worker/flowforge_worker/workflows.py
FLOWFORGE_FLOW_NAME = "FlowforgeFlow"


async def start_flowforge_flow(
    client: Client,
    *,
    task_queue: str,
    workflow_id: str,
    tenant_id: str,
    flow_id: str,
    flow_version: str,
    ir: dict[str, Any] | None = None,
    memo: dict[str, Any] | None = None,
) -> WorkflowHandle:
    """
    Start FlowforgeFlow with TenantId/FlowId/FlowVersion SAs and
    fairness_key = tenant_id. Never put secrets in Search Attributes.

    Optional memo pins run metadata (e.g. published version) without SAs PII.
    """
    pin_memo = {
        "tenant_id": tenant_id,
        "flow_id": flow_id,
        "flow_version": flow_version,
        **(memo or {}),
    }
    return await client.start_workflow(
        FLOWFORGE_FLOW_NAME,
        ir or {},
        id=workflow_id,
        task_queue=task_queue,
        search_attributes=run_search_attributes(
            tenant_id=tenant_id,
            flow_id=flow_id,
            flow_version=flow_version,
        ),
        priority=Priority(fairness_key=tenant_id),
        memo=pin_memo,
    )
