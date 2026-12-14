"""Critical-path tests for B1 Flows home: list, search/filter, new draft."""

from __future__ import annotations

import hashlib
import json
import uuid

from fastapi.testclient import TestClient

import app.db as db
from app.models import FlowVersion


def _create_flow(client: TestClient, *, name: str, description: str | None = None) -> dict:
    response = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": name,
            "description": description,
            "draft_graph": {},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_list_flows_search_and_status_filter(client: TestClient) -> None:
    vendor = _create_flow(client, name="Vendor onboarding", description="Kickoff path")
    invoice = _create_flow(client, name="Invoice approve")
    _create_flow(client, name="Nightly sync")

    # Publish Vendor onboarding as v1 so status filter can distinguish drafts.
    ir = {"nodes": [{"id": "n1", "type": "End"}], "edges": []}
    content_hash = hashlib.sha256(json.dumps(ir, sort_keys=True).encode()).hexdigest()
    with db.SessionLocal() as session:
        session.add(
            FlowVersion(
                flow_id=uuid.UUID(vendor["id"]),
                version=3,
                ir=ir,
                content_hash=content_hash,
                changelog="v3",
            )
        )
        session.commit()

    all_rows = client.get("/api/flows", params={"tenant_id": "acme"})
    assert all_rows.status_code == 200
    assert len(all_rows.json()) == 3

    search = client.get("/api/flows", params={"tenant_id": "acme", "q": "vendor"})
    assert search.status_code == 200
    matched = search.json()
    assert len(matched) == 1
    assert matched[0]["name"] == "Vendor onboarding"
    assert matched[0]["status"] == "published"
    assert matched[0]["latest_version"] == 3

    drafts = client.get("/api/flows", params={"tenant_id": "acme", "status": "draft"})
    assert drafts.status_code == 200
    draft_names = {row["name"] for row in drafts.json()}
    assert draft_names == {"Invoice approve", "Nightly sync"}
    assert all(row["status"] == "draft" and row["latest_version"] is None for row in drafts.json())

    published = client.get("/api/flows", params={"tenant_id": "acme", "status": "published"})
    assert published.status_code == 200
    assert len(published.json()) == 1
    assert published.json()[0]["id"] == vendor["id"]

    # Search by description
    by_desc = client.get("/api/flows", params={"tenant_id": "acme", "q": "kickoff"})
    assert len(by_desc.json()) == 1
    assert by_desc.json()[0]["id"] == vendor["id"]

    # Tenant isolation
    other = client.get("/api/flows", params={"tenant_id": "other"})
    assert other.json() == []

    assert invoice["id"]  # created


def test_new_flow_creates_editable_empty_draft(client: TestClient) -> None:
    created = client.post(
        "/api/flows",
        json={"tenant_id": "acme", "name": "Untitled flow"},
    )
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Untitled flow"
    assert body["draft_graph"]["nodes"] == []
    assert body["draft_graph"]["edges"] == []

    loaded = client.get(f"/api/flows/{body['id']}?tenant_id=acme")
    assert loaded.status_code == 200
    assert loaded.json()["draft_graph"] == body["draft_graph"]

    save = client.put(
        f"/api/flows/{body['id']}/draft?tenant_id=acme",
        json={
            "draft_graph": {
                "nodes": [{"id": "n1", "type": "Manual"}],
                "edges": [],
                "meta": {"schema": "flowforge.graph.v0"},
            }
        },
    )
    assert save.status_code == 200
    assert save.json()["draft_graph"]["nodes"][0]["type"] == "Manual"
