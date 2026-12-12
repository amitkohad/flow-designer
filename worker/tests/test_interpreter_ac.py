"""Critical-path A4 tests: interpreter Workflow, SAs, Fairness, Worker restart."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from flowforge_temporal.search_attributes import (
    CUSTOM_SEARCH_ATTRIBUTE_KEYS,
    FLOW_ID_KEY,
    FLOW_VERSION_KEY,
    TENANT_ID_KEY,
    run_search_attributes,
)
from flowforge_temporal.start import start_flowforge_flow
from flowforge_worker.activities import (
    durable_noop_activity,
    http_request_activity,
    noop_activity,
)
from flowforge_worker.workflows import FlowforgeFlow

TASK_QUEUE = "flowforge-a4-test"
_ACTIVITIES = [noop_activity, durable_noop_activity, http_request_activity]


@pytest.mark.asyncio
async def test_interpreter_workflow_and_noop_run() -> None:
    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=_ACTIVITIES,
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=f"wf-{uuid.uuid4().hex[:10]}",
                tenant_id="acme",
                flow_id="flow-1",
                flow_version="1",
                ir={"nodes": [{"id": "n1", "type": "End"}], "edges": []},
            )
            result = await handle.result()

    assert result["status"] == "completed"
    assert result["activity_result"] == "noop-ok"
    assert result["node_count"] == 1


@pytest.mark.asyncio
async def test_start_sets_search_attributes_and_fairness_key() -> None:
    tenant = "tenant-fair"
    flow_id = "flow-sa"
    version = "3"

    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=_ACTIVITIES,
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=f"wf-sa-{uuid.uuid4().hex[:8]}",
                tenant_id=tenant,
                flow_id=flow_id,
                flow_version=version,
                ir={"nodes": [], "edges": []},
            )
            desc = await handle.describe()
            await handle.result()

    typed = desc.typed_search_attributes
    assert typed.get(TENANT_ID_KEY) == tenant
    assert typed.get(FLOW_ID_KEY) == flow_id
    assert typed.get(FLOW_VERSION_KEY) == version
    # Fairness key = tenant (Priority on start); exposed on raw execution info.
    assert desc.raw_info.priority.fairness_key == tenant



@pytest.mark.asyncio
async def test_worker_restart_mid_activity_resumes() -> None:
    """Activity in flight when Worker dies; new Worker completes the run."""
    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        handle = await start_flowforge_flow(
            env.client,
            task_queue=TASK_QUEUE,
            workflow_id=f"wf-restart-{uuid.uuid4().hex[:8]}",
            tenant_id="acme",
            flow_id="flow-restart",
            flow_version="1",
            ir={"nodes": [], "edges": [], "_test_hold_seconds": 3.0},
        )

        worker1 = Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=_ACTIVITIES,
        )
        async with worker1:
            # Let the durable Activity start holding.
            await asyncio.sleep(0.8)

        # Worker1 gone; Activity should be retried on Worker2 without manual recovery.
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=_ACTIVITIES,
        ):
            result = await asyncio.wait_for(handle.result(), timeout=60)

    assert result["status"] == "completed"
    assert result["activity_result"] == "durable-noop-ok"


def test_run_search_attributes_reject_empty() -> None:
    with pytest.raises(ValueError):
        run_search_attributes(tenant_id="", flow_id="f", flow_version="1")
