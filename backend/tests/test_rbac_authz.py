"""I1 critical path: role matrix + Approvals Submit forbidden without approver."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.rbac import Permission, Role, has_permission, permissions_for_roles


def test_role_permission_matrix() -> None:
    assert has_permission({Role.EDITOR}, Permission.EDIT_DRAFT)
    assert not has_permission({Role.EDITOR}, Permission.PUBLISH)
    assert not has_permission({Role.EDITOR}, Permission.OPERATE_RUN)
    assert not has_permission({Role.EDITOR}, Permission.APPROVE)

    assert has_permission({Role.PUBLISHER}, Permission.PUBLISH)
    assert not has_permission({Role.PUBLISHER}, Permission.EDIT_DRAFT)
    assert not has_permission({Role.PUBLISHER}, Permission.APPROVE)

    assert has_permission({Role.OPERATOR}, Permission.OPERATE_RUN)
    assert not has_permission({Role.OPERATOR}, Permission.PUBLISH)

    assert has_permission({Role.APPROVER}, Permission.APPROVE)
    assert not has_permission({Role.APPROVER}, Permission.OPERATE_RUN)

    combined = permissions_for_roles({Role.EDITOR, Role.PUBLISHER})
    assert Permission.EDIT_DRAFT in combined
    assert Permission.PUBLISH in combined
    assert Permission.APPROVE not in combined


def _headers(*roles: str, user: str = "priya") -> dict[str, str]:
    return {
        "X-Flowforge-User": user,
        "X-Flowforge-Roles": ",".join(roles),
    }


def _publishable_graph() -> dict:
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
        "meta": {"schema": "flowforge.graph.v0"},
    }


def test_editor_cannot_publish(client: TestClient) -> None:
    created = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "RBAC",
            "draft_graph": _publishable_graph(),
        },
        headers=_headers("editor"),
    )
    assert created.status_code == 201
    flow_id = created.json()["id"]

    denied = client.post(
        f"/api/flows/{flow_id}/publish?tenant_id=acme",
        json={"changelog": "nope"},
        headers=_headers("editor"),
    )
    assert denied.status_code == 403
    detail = denied.json()["detail"]
    assert detail["message"] == "forbidden"
    assert detail["permission"] == "publish"

    allowed = client.post(
        f"/api/flows/{flow_id}/publish?tenant_id=acme",
        json={"changelog": "ok"},
        headers=_headers("publisher"),
    )
    assert allowed.status_code == 201, allowed.text


def test_approver_required_for_submit_decision(client: TestClient) -> None:
    denied = client.post(
        "/api/approvals/decisions",
        json={
            "task_id": "demo-approve-vendor",
            "decision": "approve",
            "note": "looks good",
        },
        headers=_headers("editor", "publisher", "operator"),
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["permission"] == "approve"

    allowed = client.post(
        "/api/approvals/decisions",
        json={
            "task_id": "demo-approve-vendor",
            "decision": "approve",
            "note": "looks good",
        },
        headers=_headers("approver", user="alex-approver"),
    )
    assert allowed.status_code == 200
    body = allowed.json()
    assert body["status"] == "accepted"
    assert body["actor"] == "alex-approver"
    assert body["decision"] == "approve"


def test_operator_required_for_cancel(client: TestClient) -> None:
    denied = client.post(
        "/api/runs/wf-demo/cancel",
        json={"reason": "stop"},
        headers=_headers("editor"),
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["permission"] == "operate_run"

    allowed = client.post(
        "/api/runs/wf-demo/cancel",
        json={"reason": "stop"},
        headers=_headers("operator"),
    )
    assert allowed.status_code == 200
    assert allowed.json()["status"] == "cancel_accepted"


def test_missing_roles_forbidden_on_gated_routes(client: TestClient) -> None:
    res = client.post(
        "/api/approvals/decisions",
        json={"decision": "reject", "task_id": "t1"},
        headers={"X-Flowforge-User": "nobody", "X-Flowforge-Roles": ""},
    )
    assert res.status_code == 403
