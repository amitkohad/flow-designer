"""Critical-path B2: published version starts interpreter pinned to that version."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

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


def test_start_run_pins_published_version_ir(client: TestClient) -> None:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "Pinned run",
            "draft_graph": _linear_draft(),
        },
    )
    flow_id = create.json()["id"]
    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={"changelog": "v1"})
    assert publish.status_code == 201
    published_ir = publish.json()["ir"]
    content_hash = publish.json()["content_hash"]

    handle = AsyncMock()
    handle.id = "wf-pinned-1"
    handle.result_run_id = "run-abc"

    class _Cfg:
        task_queue = "flowforge-dev"

        def public_dict(self) -> dict[str, Any]:
            return {"task_queue": self.task_queue}

    with (
        patch("app.run_start.load_temporal_config", return_value=_Cfg()),
        patch("app.run_start.connect_temporal_client", new_callable=AsyncMock) as connect,
        patch("app.run_start.start_flowforge_flow", new_callable=AsyncMock) as start,
    ):
        connect.return_value = object()
        start.return_value = handle
        response = client.post(f"/api/flows/{flow_id}/versions/1/runs?tenant_id=acme", json={})

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["flow_version"] == 1
    assert body["content_hash"] == content_hash
    assert body["search_attributes"]["FlowVersion"] == "1"
    assert body["search_attributes"]["FlowId"] == flow_id
    assert body["fairness_key"] == "acme"

    kwargs = start.await_args.kwargs
    assert kwargs["flow_version"] == "1"
    assert kwargs["flow_id"] == flow_id
    assert kwargs["tenant_id"] == "acme"
    assert kwargs["ir"]["schema"] == "flowforge.ir.v0"
    assert kwargs["ir"]["nodes"] == published_ir["nodes"]
    assert kwargs["memo"]["content_hash"] == content_hash
