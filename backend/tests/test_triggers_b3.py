"""Critical-path B3: Run now + webhook → StartWorkflow for flow_version."""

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


def _publish(client: TestClient) -> str:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "Trigger demo",
            "draft_graph": _linear_draft(),
        },
    )
    assert create.status_code == 201, create.text
    flow_id = create.json()["id"]
    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={"changelog": "v1"})
    assert publish.status_code == 201, publish.text
    return flow_id


class _Cfg:
    task_queue = "flowforge-dev"

    def public_dict(self) -> dict[str, Any]:
        return {"task_queue": self.task_queue}


def _mock_start(handle_id: str = "wf-run-now"):
    handle = AsyncMock()
    handle.id = handle_id
    handle.result_run_id = "run-xyz"
    return handle


def test_run_now_starts_latest_published_with_inputs(client: TestClient) -> None:
    flow_id = _publish(client)
    handle = _mock_start("wf-run-now-1")

    with (
        patch("app.run_start.load_temporal_config", return_value=_Cfg()),
        patch("app.run_start.connect_temporal_client", new_callable=AsyncMock) as connect,
        patch("app.run_start.start_flowforge_flow", new_callable=AsyncMock) as start,
    ):
        connect.return_value = object()
        start.return_value = handle
        response = client.post(
            f"/api/flows/{flow_id}/run-now?tenant_id=acme",
            json={"inputs": {"vendor": "acme-corp"}},
        )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["flow_version"] == 1
    assert body["trigger"] == "run_now"
    assert body["search_attributes"]["FlowVersion"] == "1"
    kwargs = start.await_args.kwargs
    assert kwargs["ir"]["inputs"] == {"vendor": "acme-corp"}
    assert kwargs["memo"]["trigger"] == "run_now"


def test_run_now_rejects_unpublished_draft(client: TestClient) -> None:
    create = client.post(
        "/api/flows",
        json={"tenant_id": "acme", "name": "Draft only", "draft_graph": _linear_draft()},
    )
    flow_id = create.json()["id"]
    response = client.post(f"/api/flows/{flow_id}/run-now?tenant_id=acme", json={})
    assert response.status_code == 409
    assert "published" in response.json()["detail"].lower()


def test_webhook_post_starts_configured_flow_version(client: TestClient) -> None:
    flow_id = _publish(client)

    # Publish a second version then pin webhook to v1 explicitly.
    client.put(
        f"/api/flows/{flow_id}/draft?tenant_id=acme",
        json={"draft_graph": _linear_draft("https://example.test/v2")},
    )
    publish_v2 = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={"changelog": "v2"})
    assert publish_v2.status_code == 201
    assert publish_v2.json()["version"] == 2

    configured = client.put(
        f"/api/flows/{flow_id}/triggers/webhook?tenant_id=acme",
        json={"flow_version": 1},
    )
    assert configured.status_code == 200, configured.text
    token = configured.json()["token"]
    assert configured.json()["flow_version"] == 1
    assert configured.json()["path"] == f"/api/webhooks/{token}"

    handle = _mock_start("wf-webhook-1")
    with (
        patch("app.run_start.load_temporal_config", return_value=_Cfg()),
        patch("app.run_start.connect_temporal_client", new_callable=AsyncMock) as connect,
        patch("app.run_start.start_flowforge_flow", new_callable=AsyncMock) as start,
    ):
        connect.return_value = object()
        start.return_value = handle
        response = client.post(
            f"/api/webhooks/{token}",
            json={"inputs": {"event": "invoice.paid"}},
        )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["flow_version"] == 1
    assert body["trigger"] == "webhook"
    kwargs = start.await_args.kwargs
    assert kwargs["flow_version"] == "1"
    assert kwargs["ir"]["inputs"] == {"event": "invoice.paid"}
    assert kwargs["memo"]["trigger"] == "webhook"


def test_webhook_unknown_token_404(client: TestClient) -> None:
    response = client.post("/api/webhooks/not-a-real-token", json={})
    assert response.status_code == 404
