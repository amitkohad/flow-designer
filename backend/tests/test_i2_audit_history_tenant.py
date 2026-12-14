"""I2 critical path: publish/approval audit, version history, tenant isolation."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _linear_draft() -> dict:
    return {
        "nodes": [
            {"id": "n1", "type": "Manual", "data": {"label": "Start"}},
            {
                "id": "n2",
                "type": "HTTP",
                "data": {"method": "GET", "url": "https://example.test"},
            },
            {"id": "n3", "type": "End"},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
        ],
    }


def _create_and_publish(
    client: TestClient,
    *,
    name: str,
    changelog: str,
    user: str = "priya-publisher",
    tenant_id: str = "acme",
) -> str:
    created = client.post(
        "/api/flows",
        json={
            "tenant_id": tenant_id,
            "name": name,
            "draft_graph": _linear_draft(),
        },
        headers={
            "X-Flowforge-User": user,
            "X-Flowforge-Roles": "editor,publisher",
        },
    )
    assert created.status_code == 201, created.text
    flow_id = created.json()["id"]
    published = client.post(
        f"/api/flows/{flow_id}/publish?tenant_id={tenant_id}",
        json={"changelog": changelog},
        headers={
            "X-Flowforge-User": user,
            "X-Flowforge-Roles": "publisher",
        },
    )
    assert published.status_code == 201, published.text
    return flow_id


def test_publish_and_approval_write_audit_events(client: TestClient) -> None:
    flow_id = _create_and_publish(
        client, name="Vendor onboarding", changelog="v1 vendor"
    )

    approved = client.post(
        "/api/approvals/decisions",
        json={
            "task_id": "demo-approve-vendor",
            "decision": "approve",
            "note": "ok for Globex",
            "tenant_id": "acme",
            "flow_id": flow_id,
        },
        headers={
            "X-Flowforge-User": "alex-approver",
            "X-Flowforge-Roles": "approver",
        },
    )
    assert approved.status_code == 200, approved.text

    events = client.get("/api/audit/events?tenant_id=acme")
    assert events.status_code == 200
    rows = events.json()
    actions = {row["action"] for row in rows}
    assert "publish" in actions
    assert "approval" in actions

    publish_rows = [r for r in rows if r["action"] == "publish"]
    assert publish_rows[0]["actor"] == "priya-publisher"
    assert publish_rows[0]["created_at"]
    assert publish_rows[0]["flow_id"] == flow_id

    approval_rows = [r for r in rows if r["action"] == "approval"]
    assert approval_rows[0]["actor"] == "alex-approver"
    assert approval_rows[0]["resource_id"] == "demo-approve-vendor"
    assert approval_rows[0]["detail"]["decision"] == "approve"


def test_version_history_lists_prior_versions_with_actor(
    client: TestClient,
) -> None:
    created = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "History demo",
            "draft_graph": _linear_draft(),
        },
    )
    flow_id = created.json()["id"]

    for n in range(1, 5):
        pub = client.post(
            f"/api/flows/{flow_id}/publish?tenant_id=acme",
            json={"changelog": f"v{n} notes"},
            headers={
                "X-Flowforge-User": f"publisher-{n}",
                "X-Flowforge-Roles": "publisher",
            },
        )
        assert pub.status_code == 201, pub.text

    history = client.get(f"/api/flows/{flow_id}/versions?tenant_id=acme")
    assert history.status_code == 200
    rows = history.json()
    assert [r["version"] for r in rows] == [4, 3, 2, 1]
    assert rows[0]["changelog"] == "v4 notes"
    assert rows[0]["published_by"] == "publisher-4"
    assert rows[3]["published_by"] == "publisher-1"
    assert all(r["published_at"] for r in rows)


def test_cross_tenant_access_fails(client: TestClient) -> None:
    flow_id = _create_and_publish(
        client, name="Acme only", changelog="private", tenant_id="acme"
    )

    # Other tenant cannot read, list history, or publish.
    assert (
        client.get(f"/api/flows/{flow_id}?tenant_id=other-co").status_code == 404
    )
    assert (
        client.get(
            f"/api/flows/{flow_id}/versions?tenant_id=other-co"
        ).status_code
        == 404
    )
    denied = client.post(
        f"/api/flows/{flow_id}/publish?tenant_id=other-co",
        json={"changelog": "steal"},
        headers={
            "X-Flowforge-User": "evil",
            "X-Flowforge-Roles": "publisher",
        },
    )
    assert denied.status_code == 404

    # Audit listing is tenant-scoped (no cross-tenant leakage).
    other_audit = client.get("/api/audit/events?tenant_id=other-co")
    assert other_audit.status_code == 200
    assert other_audit.json() == []
