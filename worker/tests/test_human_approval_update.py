"""Critical-path D1: HumanApproval awaits Update + projection + idempotent reject."""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from flowforge_ir import compile_draft_to_ir
from flowforge_temporal.search_attributes import CUSTOM_SEARCH_ATTRIBUTE_KEYS
from flowforge_temporal.start import start_flowforge_flow
from temporalio.client import WorkflowUpdateFailedError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from flowforge_worker.activities import (
    complete_human_task_activity,
    create_human_task_activity,
    durable_noop_activity,
    http_request_activity,
    noop_activity,
)
from flowforge_worker.human_tasks_db import create_open_task
from flowforge_worker.workflows import APPROVAL_UPDATE_NAME, FlowforgeFlow

TASK_QUEUE = "flowforge-d1-human-approval"

# Prefer test DB so projection rows do not collide with local data.
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://flowforge:flowforge@127.0.0.1:5432/flowforge_test",
)


def _approval_ir(*, assignees: list[str] | None = None) -> dict:
    return compile_draft_to_ir(
        {
            "nodes": [
                {"id": "n1", "type": "Manual"},
                {
                    "id": "n2",
                    "type": "HumanApproval",
                    "data": {
                        "label": "Approve vendor",
                        "assignees": assignees or ["finance@acme.test"],
                    },
                },
                {"id": "n3", "type": "End"},
            ],
            "edges": [
                {"source": "n1", "target": "n2"},
                {"source": "n2", "target": "n3"},
            ],
        }
    )


def _activities() -> list:
    return [
        noop_activity,
        durable_noop_activity,
        http_request_activity,
        create_human_task_activity,
        complete_human_task_activity,
    ]


@pytest.fixture(scope="module", autouse=True)
def _migrate_test_db() -> None:
    """Ensure human_tasks tables exist for worker projection Activities."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    url = os.environ["DATABASE_URL"]
    engine = create_engine(url)
    with engine.begin() as conn:
        # Keep schema; create tables if missing via alembic upgrade.
        conn.execute(text("SELECT 1"))
    engine.dispose()

    cfg = Config("/agent/repos/flow-designer/backend/alembic.ini")
    cfg.set_main_option("sqlalchemy.url", url)
    # alembic.ini is relative to backend cwd for script_location
    prev = os.getcwd()
    try:
        os.chdir("/agent/repos/flow-designer/backend")
        command.upgrade(cfg, "head")
    finally:
        os.chdir(prev)


@pytest.mark.asyncio
async def test_human_approval_awaits_update_and_completes_inbox() -> None:
    ir = _approval_ir()
    ir["_run_context"] = {
        "tenant_id": "acme",
        "flow_id": "flow-d1",
        "flow_version": "1",
    }
    workflow_id = f"wf-d1-{uuid.uuid4().hex[:10]}"

    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=_activities(),
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=workflow_id,
                tenant_id="acme",
                flow_id="flow-d1",
                flow_version="1",
                ir=ir,
            )

            # Wait until inbox projection row exists for assignees.
            task_row = None
            for _ in range(50):
                from sqlalchemy import create_engine, text

                engine = create_engine(os.environ["DATABASE_URL"])
                with engine.connect() as conn:
                    row = conn.execute(
                        text(
                            "SELECT id::text, status, assignees::text "
                            "FROM human_tasks WHERE workflow_id = :wf AND node_id = 'n2'"
                        ),
                        {"wf": workflow_id},
                    ).fetchone()
                engine.dispose()
                if row is not None:
                    task_row = row
                    break
                await asyncio.sleep(0.05)

            assert task_row is not None, "inbox projection row was not created"
            assert task_row[1] == "open"
            assert "finance@acme.test" in task_row[2]

            update_result = await handle.execute_update(
                APPROVAL_UPDATE_NAME,
                {
                    "decision": "approve",
                    "actor_id": "finance@acme.test",
                    "note": "Looks good",
                },
            )
            assert update_result["status"] == "accepted"
            assert update_result["decision"] == "approve"

            result = await handle.result()

    assert result["status"] == "completed"
    assert [s["type"] for s in result["steps"]] == [
        "Manual",
        "HumanApproval",
        "End",
    ]
    assert result["approval_results"][0]["decision"] == "approve"
    assert result["approval_results"][0]["actor_id"] == "finance@acme.test"

    from sqlalchemy import create_engine, text

    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.connect() as conn:
        done = conn.execute(
            text(
                "SELECT ht.status, ad.actor_id, ad.decision, ad.decided_at IS NOT NULL "
                "FROM human_tasks ht "
                "JOIN approval_decisions ad ON ad.human_task_id = ht.id "
                "WHERE ht.workflow_id = :wf"
            ),
            {"wf": workflow_id},
        ).fetchone()
    engine.dispose()
    assert done is not None
    assert done[0] == "completed"
    assert done[1] == "finance@acme.test"
    assert done[2] == "approve"
    assert done[3] is True


@pytest.mark.asyncio
async def test_duplicate_submit_is_rejected_safely() -> None:
    ir = _approval_ir(assignees=["ops@acme.test"])
    ir["_run_context"] = {
        "tenant_id": "acme",
        "flow_id": "flow-d1-dup",
        "flow_version": "2",
    }
    workflow_id = f"wf-d1-dup-{uuid.uuid4().hex[:8]}"

    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=_activities(),
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=workflow_id,
                tenant_id="acme",
                flow_id="flow-d1-dup",
                flow_version="2",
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

            first = await handle.execute_update(
                APPROVAL_UPDATE_NAME,
                {"decision": "reject", "actor_id": "ops@acme.test", "note": "no"},
            )
            assert first["status"] == "accepted"

            with pytest.raises(WorkflowUpdateFailedError):
                await handle.execute_update(
                    APPROVAL_UPDATE_NAME,
                    {
                        "decision": "approve",
                        "actor_id": "ops@acme.test",
                        "note": "retry",
                    },
                )

            result = await handle.result()

    assert result["status"] == "completed"
    assert result["approval_results"][0]["decision"] == "reject"


def test_create_open_task_is_idempotent() -> None:
    params = {
        "tenant_id": "acme",
        "workflow_id": f"wf-idem-{uuid.uuid4().hex[:8]}",
        "run_id": "run-1",
        "flow_id": "f1",
        "flow_version": "1",
        "node_id": "n-approve",
        "label": "Approve",
        "assignees": ["a@acme.test"],
    }
    first = create_open_task(params)
    second = create_open_task(params)
    assert first["id"] == second["id"]
    assert first["status"] == "open"
