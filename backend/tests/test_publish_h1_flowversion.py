"""
Critical-path H1 (010 T001/T003): immutable content-hashed FlowVersion + validation gate.

AC:
1. Valid graph publish → immutable content-hashed flow_version stored
2. Invalid Merge/graph → publish blocked with actionable errors
3. In-flight / pinned run on v3 stays on v3 when v4 publishes
"""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import db as app_db
from app.models import FlowVersion
from app.publish_gate import FlowVersionImmutabilityError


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


def _zero_inbound_merge_draft() -> dict:
    return {
        "nodes": [
            {"id": "n-manual", "type": "Manual"},
            {"id": "n-split", "type": "Split", "data": {"paths": ["PATH A", "PATH B"]},
            },
            {"id": "n-a", "type": "Wait", "data": {"duration_seconds": 0.01}},
            {"id": "n-b", "type": "Wait", "data": {"duration_seconds": 0.01}},
            {
                "id": "n-merge",
                "type": "Merge",
                "data": {"join_policy": {"mode": "wait_all"}},
            },
            {"id": "n-end-a", "type": "End"},
            {"id": "n-end-b", "type": "End"},
            {"id": "n-end", "type": "End"},
        ],
        "edges": [
            {"source": "n-manual", "target": "n-split"},
            {"source": "n-split", "target": "n-a", "pathLabel": "PATH A"},
            {"source": "n-split", "target": "n-b", "pathLabel": "PATH B"},
            {"source": "n-a", "target": "n-end-a"},
            {"source": "n-b", "target": "n-end-b"},
            {"source": "n-merge", "target": "n-end"},
        ],
    }


def _create_and_publish(
    client: TestClient, *, name: str, draft: dict, changelog: str
) -> tuple[str, dict]:
    create = client.post(
        "/api/flows",
        json={"tenant_id": "acme", "name": name, "draft_graph": draft},
    )
    assert create.status_code == 201, create.text
    flow_id = create.json()["id"]
    publish = client.post(
        f"/api/flows/{flow_id}/publish?tenant_id=acme", json={"changelog": changelog}
    )
    assert publish.status_code == 201, publish.text
    return flow_id, publish.json()


def test_h1_ac1_valid_publish_stores_content_hashed_version(
    client: TestClient,
) -> None:
    flow_id, body = _create_and_publish(
        client,
        name="H1 valid",
        draft=_linear_draft(),
        changelog="v1",
    )
    assert body["version"] == 1
    assert len(body["content_hash"]) == 64
    assert body["ir"]["schema"] == "flowforge.ir.v0"
    assert body["changelog"] == "v1"

    loaded = client.get(f"/api/flows/{flow_id}/versions/1?tenant_id=acme")
    assert loaded.status_code == 200
    assert loaded.json()["content_hash"] == body["content_hash"]
    assert loaded.json()["ir"] == body["ir"]


def test_h1_ac2_invalid_merge_blocked_with_actionable_errors(
    client: TestClient,
) -> None:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "H1 bad merge",
            "draft_graph": _zero_inbound_merge_draft(),
        },
    )
    flow_id = create.json()["id"]
    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={})
    assert publish.status_code == 422
    detail = publish.json()["detail"]
    assert detail["message"] == "graph validation failed"
    assert any("zero inbound" in e for e in detail["errors"])

    missing = client.get(f"/api/flows/{flow_id}/versions/1?tenant_id=acme")
    assert missing.status_code == 404


def test_h1_ac3_in_flight_v3_stays_pinned_when_v4_publishes(
    client: TestClient,
) -> None:
    """Publish thrice to v3, pin a run, publish v4 — v3 IR/hash and pin unchanged."""
    flow_id, _ = _create_and_publish(
        client, name="H1 pin", draft=_linear_draft(url="https://v1.test"), changelog="v1"
    )
    for label, url in (("v2", "https://v2.test"), ("v3", "https://v3.test")):
        save = client.put(
            f"/api/flows/{flow_id}/draft?tenant_id=acme",
            json={"draft_graph": _linear_draft(url=url)},
        )
        assert save.status_code == 200, save.text
        pub = client.post(
            f"/api/flows/{flow_id}/publish?tenant_id=acme", json={"changelog": label}
        )
        assert pub.status_code == 201, pub.text

    v3 = client.get(f"/api/flows/{flow_id}/versions/3?tenant_id=acme")
    assert v3.status_code == 200
    v3_body = v3.json()
    assert v3_body["version"] == 3
    v3_hash = v3_body["content_hash"]
    v3_ir = v3_body["ir"]
    assert any(
        n.get("type") == "HTTP" and n.get("config", {}).get("url") == "https://v3.test"
        for n in v3_ir["nodes"]
    )

    handle = AsyncMock()
    handle.id = "wf-h1-v3"
    handle.result_run_id = "run-h1-v3"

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
        run_v3 = client.post(f"/api/flows/{flow_id}/versions/3/runs?tenant_id=acme", json={})

    assert run_v3.status_code == 201, run_v3.text
    assert run_v3.json()["flow_version"] == 3
    assert run_v3.json()["content_hash"] == v3_hash
    assert run_v3.json()["search_attributes"]["FlowVersion"] == "3"
    assert start.await_args.kwargs["flow_version"] == "3"
    assert start.await_args.kwargs["ir"]["nodes"] == v3_ir["nodes"]
    assert start.await_args.kwargs["memo"]["content_hash"] == v3_hash

    # Publish v4 with a different graph — must not mutate v3.
    save_v4 = client.put(
        f"/api/flows/{flow_id}/draft?tenant_id=acme",
        json={"draft_graph": _linear_draft(url="https://v4.test")},
    )
    assert save_v4.status_code == 200
    pub_v4 = client.post(
        f"/api/flows/{flow_id}/publish?tenant_id=acme", json={"changelog": "v4"}
    )
    assert pub_v4.status_code == 201, pub_v4.text
    assert pub_v4.json()["version"] == 4
    assert pub_v4.json()["content_hash"] != v3_hash

    v3_after = client.get(f"/api/flows/{flow_id}/versions/3?tenant_id=acme")
    assert v3_after.status_code == 200
    assert v3_after.json()["content_hash"] == v3_hash
    assert v3_after.json()["ir"] == v3_ir
    assert v3_after.json()["changelog"] == "v3"

    # Explicit pin to v3 after v4 still starts with v3 IR (in-flight stays on v3).
    with (
        patch("app.run_start.load_temporal_config", return_value=_Cfg()),
        patch("app.run_start.connect_temporal_client", new_callable=AsyncMock) as connect,
        patch("app.run_start.start_flowforge_flow", new_callable=AsyncMock) as start2,
    ):
        connect.return_value = object()
        start2.return_value = handle
        run_again = client.post(f"/api/flows/{flow_id}/versions/3/runs?tenant_id=acme", json={})

    assert run_again.status_code == 201
    assert run_again.json()["flow_version"] == 3
    assert run_again.json()["content_hash"] == v3_hash
    assert start2.await_args.kwargs["flow_version"] == "3"
    assert start2.await_args.kwargs["ir"]["nodes"] == v3_ir["nodes"]


def test_h1_flow_version_rows_reject_orm_updates(client: TestClient) -> None:
    flow_id, body = _create_and_publish(
        client,
        name="H1 immutable ORM",
        draft=_linear_draft(),
        changelog="locked",
    )
    version_id = body["id"]

    # Use app_db.SessionLocal (not a stale import) so tests hit the migrated engine.
    db: Session = app_db.SessionLocal()
    try:
        row = db.get(FlowVersion, uuid.UUID(version_id))
        assert row is not None
        row.changelog = "mutated"
        with pytest.raises(FlowVersionImmutabilityError, match="immutable"):
            db.commit()
        db.rollback()
    finally:
        db.close()

    loaded = client.get(f"/api/flows/{flow_id}/versions/1?tenant_id=acme")
    assert loaded.json()["changelog"] == "locked"
