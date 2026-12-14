"""Critical-path B2 tests: publish gate + immutable version IR (T011/T013)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _linear_draft(url: str = "https://example.test/ok") -> dict:
    return {
        "nodes": [
            {"id": "n1", "type": "Manual", "data": {"label": "Start"}},
            {"id": "n2", "type": "HTTP", "data": {"method": "GET", "url": url}},
            {"id": "n3", "type": "End"},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
        ],
    }


def test_publish_valid_linear_graph_creates_immutable_version(
    client: TestClient,
) -> None:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "Manual HTTP End",
            "draft_graph": _linear_draft(),
        },
    )
    assert create.status_code == 201
    flow_id = create.json()["id"]

    publish = client.post(
        f"/api/flows/{flow_id}/publish?tenant_id=acme",
        json={"changelog": "b2 demo"},
    )
    assert publish.status_code == 201, publish.text
    body = publish.json()
    assert body["version"] == 1
    assert body["changelog"] == "b2 demo"
    assert body["content_hash"]
    assert body["ir"]["schema"] == "flowforge.ir.v0"
    assert body["ir"]["entry"] == "n1"
    assert [n["type"] for n in body["ir"]["nodes"]] == ["Manual", "HTTP", "End"]

    loaded = client.get(f"/api/flows/{flow_id}/versions/1?tenant_id=acme")
    assert loaded.status_code == 200
    assert loaded.json()["ir"] == body["ir"]
    assert loaded.json()["content_hash"] == body["content_hash"]


def test_publish_invalid_graph_is_blocked(client: TestClient) -> None:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "Broken",
            "draft_graph": {
                "nodes": [{"id": "n1", "type": "Manual"}],
                "edges": [],
            },
        },
    )
    flow_id = create.json()["id"]

    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={})
    assert publish.status_code == 422
    detail = publish.json()["detail"]
    assert detail["message"] == "graph validation failed"
    assert detail["errors"]
