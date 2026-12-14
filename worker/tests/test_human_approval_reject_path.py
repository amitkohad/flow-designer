"""Critical-path D2: Reject Update follows reject-labeled graph path."""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from flowforge_ir import compile_draft_to_ir
from flowforge_temporal.search_attributes import CUSTOM_SEARCH_ATTRIBUTE_KEYS
from flowforge_temporal.start import start_flowforge_flow
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from flowforge_worker.activities import (
    complete_human_task_activity,
    create_human_task_activity,
    durable_noop_activity,
    http_request_activity,
    noop_activity,
)
from flowforge_worker.workflows import APPROVAL_UPDATE_NAME, FlowforgeFlow

TASK_QUEUE = "flowforge-d2-reject-path"

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://flowforge:flowforge@127.0.0.1:5432/flowforge_test",
)


@pytest.fixture(scope="module", autouse=True)
def _migrate_test_db() -> None:
    from alembic import command
    from alembic.config import Config

    url = os.environ["DATABASE_URL"]
    cfg = Config("/agent/repos/flow-designer/backend/alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    prev = os.getcwd()
    try:
        os.chdir("/agent/repos/flow-designer/backend")
        command.upgrade(cfg, "head")
    finally:
        os.chdir(prev)


@pytest.mark.asyncio
async def test_reject_follows_reject_path_to_end() -> None:
    ir = compile_draft_to_ir(
        {
            "nodes": [
                {"id": "n1", "type": "Manual"},
                {
                    "id": "n2",
                    "type": "HumanApproval",
                    "data": {
                        "label": "Approve vendor",
                        "assignees": ["ops@acme.test"],
                    },
                },
                {"id": "n-approve-end", "type": "End"},
                {"id": "n-reject-end", "type": "End"},
            ],
            "edges": [
                {"source": "n1", "target": "n2"},
                {
                    "source": "n2",
                    "target": "n-approve-end",
                    "path_label": "approve",
                },
                {
                    "source": "n2",
                    "target": "n-reject-end",
                    "path_label": "reject",
                },
            ],
        }
    )
    ir["_run_context"] = {
        "tenant_id": "acme",
        "flow_id": "flow-d2",
        "flow_version": "1",
    }
    workflow_id = f"wf-d2-rej-{uuid.uuid4().hex[:8]}"

    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=[
                noop_activity,
                durable_noop_activity,
                http_request_activity,
                create_human_task_activity,
                complete_human_task_activity,
            ],
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=workflow_id,
                tenant_id="acme",
                flow_id="flow-d2",
                flow_version="1",
                ir=ir,
            )

            for _ in range(50):
                from sqlalchemy import create_engine, text

                engine = create_engine(os.environ["DATABASE_URL"])
                with engine.connect() as conn:
                    row = conn.execute(
                        text(
                            "SELECT 1 FROM human_tasks WHERE workflow_id = :wf"
                        ),
                        {"wf": workflow_id},
                    ).fetchone()
                engine.dispose()
                if row is not None:
                    break
                await asyncio.sleep(0.05)

            await handle.execute_update(
                APPROVAL_UPDATE_NAME,
                {
                    "decision": "reject",
                    "actor_id": "ops@acme.test",
                    "note": "Not ready",
                },
            )
            result = await handle.result()

    assert result["status"] == "completed"
    assert result["approval_results"][0]["decision"] == "reject"
    step_ids = [s["id"] for s in result["steps"]]
    assert "n-reject-end" in step_ids
    assert "n-approve-end" not in step_ids
