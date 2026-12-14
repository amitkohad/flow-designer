"""Critical-path D2: Submit decision → Temporal Update + inbox list context."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient


def _headers(*roles: str, user: str = "alex-approver") -> dict[str, str]:
    return {
        "X-Flowforge-User": user,
        "X-Flowforge-Roles": ",".join(roles),
    }


def test_list_open_approval_includes_run_context(
    client: TestClient, migrated_database: str
) -> None:
    from app.db import SessionLocal, configure_engine
    from app.models import HumanTask

    configure_engine(migrated_database)
    task_id = uuid.uuid4()
    with SessionLocal() as db:
        db.add(
            HumanTask(
                id=task_id,
                tenant_id="acme",
                workflow_id="wf-approve-vendor",
                run_id="run-9",
                flow_id="flow-globex",
                flow_version="4",
                node_id="n-approve",
                label="Approve vendor for Globex",
                status="open",
                assignees=["finance@acme.test"],
                created_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    res = client.get(
        "/api/approvals",
        params={"tenant_id": "acme", "status": "open"},
        headers=_headers("approver"),
    )
    assert res.status_code == 200
    row = next(r for r in res.json() if r["id"] == str(task_id))
    assert row["label"] == "Approve vendor for Globex"
    assert row["workflow_id"] == "wf-approve-vendor"
    assert row["flow_id"] == "flow-globex"
    assert row["assignees"] == ["finance@acme.test"]


def test_submit_decision_executes_temporal_update(
    client: TestClient, migrated_database: str
) -> None:
    from app.db import SessionLocal, configure_engine
    from app.models import HumanTask

    configure_engine(migrated_database)
    task_id = uuid.uuid4()
    with SessionLocal() as db:
        db.add(
            HumanTask(
                id=task_id,
                tenant_id="acme",
                workflow_id="wf-live-1",
                run_id="run-1",
                flow_id="flow-1",
                flow_version="1",
                node_id="n-approve",
                label="Approve vendor",
                status="open",
                assignees=["finance@acme.test"],
                created_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    handle = MagicMock()
    handle.execute_update = AsyncMock(
        return_value={
            "status": "accepted",
            "decision": "approve",
            "actor_id": "alex-approver",
            "task_id": str(task_id),
        }
    )
    client_mock = MagicMock()
    client_mock.get_workflow_handle.return_value = handle

    with (
        patch("app.approvals.load_temporal_config") as load_cfg,
        patch(
            "app.approvals.connect_temporal_client", new_callable=AsyncMock
        ) as connect,
    ):
        load_cfg.return_value = MagicMock(task_queue="flowforge")
        connect.return_value = client_mock
        res = client.post(
            "/api/approvals/decisions",
            json={
                "task_id": str(task_id),
                "decision": "approve",
                "note": "Looks good",
            },
            headers=_headers("approver"),
        )

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "accepted"
    assert body["workflow_id"] == "wf-live-1"
    assert body["update"]["status"] == "accepted"
    handle.execute_update.assert_awaited_once()
    args, _kwargs = handle.execute_update.await_args
    assert args[0] == "submit_approval"
    assert args[1]["decision"] == "approve"
    assert args[1]["actor_id"] == "alex-approver"
    assert args[1]["note"] == "Looks good"


def test_submit_completed_task_conflicts(
    client: TestClient, migrated_database: str
) -> None:
    from app.db import SessionLocal, configure_engine
    from app.models import HumanTask

    configure_engine(migrated_database)
    task_id = uuid.uuid4()
    with SessionLocal() as db:
        db.add(
            HumanTask(
                id=task_id,
                tenant_id="acme",
                workflow_id="wf-done",
                run_id="run-2",
                flow_id="flow-1",
                flow_version="1",
                node_id="n-approve",
                label="Approve vendor",
                status="completed",
                assignees=["finance@acme.test"],
                created_at=datetime.now(timezone.utc),
                completed_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    res = client.post(
        "/api/approvals/decisions",
        json={"task_id": str(task_id), "decision": "reject"},
        headers=_headers("approver"),
    )
    assert res.status_code == 409
