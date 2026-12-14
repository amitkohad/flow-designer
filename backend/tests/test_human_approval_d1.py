"""Critical-path D1: human_tasks tables + inbox projection API."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _approval_draft() -> dict:
    return {
        "nodes": [
            {"id": "n1", "type": "Manual", "data": {"label": "Start"}},
            {
                "id": "n2",
                "type": "HumanApproval",
                "data": {
                    "label": "Approve vendor",
                    "assignees": ["finance@acme.test", "ops@acme.test"],
                },
            },
            {"id": "n3", "type": "End"},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
        ],
    }


def test_publish_human_approval_ir_with_assignees(client: TestClient) -> None:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "Vendor approval",
            "draft_graph": _approval_draft(),
        },
    )
    assert create.status_code == 201
    flow_id = create.json()["id"]

    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={"changelog": "d1"})
    assert publish.status_code == 201, publish.text
    human = next(n for n in publish.json()["ir"]["nodes"] if n["type"] == "HumanApproval")
    assert human["config"]["assignees"] == ["finance@acme.test", "ops@acme.test"]
    assert human["config"]["update_name"] == "submit_approval"


def test_publish_rejects_human_approval_without_assignees(client: TestClient) -> None:
    draft = _approval_draft()
    draft["nodes"][1]["data"] = {"label": "Approve vendor"}
    create = client.post(
        "/api/flows",
        json={"tenant_id": "acme", "name": "Broken approval", "draft_graph": draft},
    )
    flow_id = create.json()["id"]
    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={})
    assert publish.status_code == 422
    errors = publish.json()["detail"]["errors"]
    assert any("assignee" in e.lower() for e in errors)


def test_inbox_projection_create_and_complete_audit(
    client: TestClient, migrated_database: str
) -> None:
    from app.db import SessionLocal, configure_engine
    from app.models import ApprovalDecision, HumanTask

    configure_engine(migrated_database)
    task_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:  # type: Session
        task = HumanTask(
            id=task_id,
            tenant_id="acme",
            workflow_id=f"wf-{uuid.uuid4().hex[:8]}",
            run_id="run-1",
            flow_id=str(uuid.uuid4()),
            flow_version="1",
            node_id="n2",
            label="Approve vendor",
            status="open",
            assignees=["finance@acme.test"],
            created_at=now,
        )
        db.add(task)
        db.commit()

    listed = client.get("/api/approvals", params={"tenant_id": "acme", "status": "open"})
    assert listed.status_code == 200
    rows = listed.json()
    assert any(r["id"] == str(task_id) for r in rows)
    match = next(r for r in rows if r["id"] == str(task_id))
    assert match["assignees"] == ["finance@acme.test"]
    assert match["decision"] is None

    with SessionLocal() as db:
        task = db.get(HumanTask, task_id)
        assert task is not None
        task.status = "completed"
        task.completed_at = datetime.now(timezone.utc)
        db.add(
            ApprovalDecision(
                id=uuid.uuid4(),
                human_task_id=task_id,
                actor_id="finance@acme.test",
                decision="approve",
                note="ok",
                update_id="upd-1",
                decided_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    refreshed = client.get(
        "/api/approvals",
        params={"tenant_id": "acme", "status": "completed", "assignee": "finance@acme.test"},
    )
    assert refreshed.status_code == 200
    done = next(r for r in refreshed.json() if r["id"] == str(task_id))
    assert done["status"] == "completed"
    assert done["completed_at"]
    assert done["decision"]["actor_id"] == "finance@acme.test"
    assert done["decision"]["decision"] == "approve"
    assert done["decision"]["decided_at"]

    detail = client.get(f"/api/approvals/{task_id}")
    assert detail.status_code == 200
    assert detail.json()["decision"]["note"] == "ok"
