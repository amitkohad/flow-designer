"""Critical-path tests for A3 Flow / FlowVersion schema + draft round-trip."""

from __future__ import annotations

import hashlib
import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app import db as app_db
from app.models import FlowVersion


def test_migration_creates_flow_and_flow_version_tables(migrated_database: str) -> None:
    app_db.configure_engine(migrated_database)
    inspector = inspect(app_db.engine)
    assert "flows" in inspector.get_table_names()
    assert "flow_versions" in inspector.get_table_names()

    flow_cols = {c["name"] for c in inspector.get_columns("flows")}
    assert {"id", "tenant_id", "name", "draft_graph"}.issubset(flow_cols)

    version_cols = {c["name"] for c in inspector.get_columns("flow_versions")}
    assert {"id", "flow_id", "version", "ir", "content_hash"}.issubset(version_cols)


def test_draft_save_reload_round_trips_graph_json(
    client: TestClient, sample_graph: dict
) -> None:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "Vendor onboarding",
            "draft_graph": {"nodes": [], "edges": []},
        },
    )
    assert create.status_code == 201
    flow_id = create.json()["id"]

    save = client.put(f"/api/flows/{flow_id}/draft?tenant_id=acme", json={"draft_graph": sample_graph})
    assert save.status_code == 200
    assert save.json()["draft_graph"] == sample_graph

    reload_ = client.get(f"/api/flows/{flow_id}?tenant_id=acme")
    assert reload_.status_code == 200
    assert reload_.json()["draft_graph"] == sample_graph
    # Exact JSON text equality (key order preserved via JSONB round-trip of dict).
    assert json.dumps(reload_.json()["draft_graph"], sort_keys=True) == json.dumps(
        sample_graph, sort_keys=True
    )


def test_flow_version_stores_immutable_ir_metadata(migrated_database: str) -> None:
    """Versions table accepts immutable IR rows (publish API is later)."""
    app_db.configure_engine(migrated_database)
    ir = {"nodes": [{"id": "n1", "type": "End"}], "edges": [], "pinned": True}
    content_hash = hashlib.sha256(json.dumps(ir, sort_keys=True).encode()).hexdigest()

    with app_db.SessionLocal() as session:
        # Insert a parent flow via SQL to avoid API coupling.
        flow_id = uuid.uuid4()
        session.execute(
            text(
                "INSERT INTO flows (id, tenant_id, name, draft_graph) "
                "VALUES (:id, :tenant, :name, CAST(:graph AS jsonb))"
            ),
            {
                "id": str(flow_id),
                "tenant": "acme",
                "name": "Published sample",
                "graph": json.dumps({"nodes": [], "edges": []}),
            },
        )
        version = FlowVersion(
            flow_id=flow_id,
            version=1,
            ir=ir,
            content_hash=content_hash,
            changelog="initial",
        )
        session.add(version)
        session.commit()
        session.refresh(version)
        loaded = session.get(FlowVersion, version.id)

    assert loaded is not None
    assert loaded.ir == ir
    assert loaded.content_hash == content_hash
    assert loaded.version == 1


def test_save_draft_missing_flow_returns_404(client: TestClient) -> None:
    missing = uuid.uuid4()
    response = client.put(
        f"/api/flows/{missing}/draft?tenant_id=acme",
        json={"draft_graph": {"nodes": [], "edges": []}},
    )
    assert response.status_code == 404
