"""G1 critical path: catalog UI data + credentials stay in secret store."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.secret_store import get_secret_payload


MVP_TYPES = {"http", "webhook", "email_slack", "python_sandbox"}


def test_catalog_lists_mvp_pack_with_auth_status(client: TestClient) -> None:
    res = client.get("/api/connectors", params={"tenant_id": "acme"})
    assert res.status_code == 200
    rows = res.json()
    assert {r["type"] for r in rows} == MVP_TYPES
    by_type = {r["type"]: r for r in rows}

    assert by_type["http"]["auth_status"] == "not_configured"
    assert by_type["http"]["title"] == "HTTP"
    assert by_type["http"]["fields"]
    assert any(f["secret"] for f in by_type["http"]["fields"])

    assert by_type["python_sandbox"]["auth_status"] == "not_required"
    assert by_type["python_sandbox"]["auth_mode"] == "none"

    # Response must never include credential plaintext keys as values.
    blob = res.text.lower()
    assert "bearer sk-" not in blob
    assert "ciphertext" not in blob


def test_configure_stores_secret_not_in_api_response(client: TestClient) -> None:
    secret_value = "Bearer sk-live-super-secret-token"
    res = client.put(
        "/api/connectors/http/configure",
        json={
            "tenant_id": "acme",
            "credentials": {
                "auth_header_name": "Authorization",
                "auth_header_value": secret_value,
            },
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["type"] == "http"
    assert body["auth_status"] == "configured"
    assert body["has_secret"] is True
    assert body["secret_ref"] is not None
    assert secret_value not in res.text
    assert "sk-live" not in res.text
    assert body["config"].get("auth_header_name") == "Authorization"
    assert "auth_header_value" not in body["config"]

    listed = client.get("/api/connectors", params={"tenant_id": "acme"})
    assert listed.status_code == 200
    http_row = next(r for r in listed.json() if r["type"] == "http")
    assert http_row["auth_status"] == "configured"
    assert secret_value not in listed.text

    # Activity-side resolve only — proves store holds the credential.
    # Import SessionLocal after fixtures rebind the engine to flowforge_test.
    from app.db import SessionLocal

    with SessionLocal() as session:
        payload = get_secret_payload(session, uuid.UUID(body["secret_ref"]))
    assert payload["auth_header_value"] == secret_value


def test_configure_requires_secret_for_http(client: TestClient) -> None:
    res = client.put(
        "/api/connectors/http/configure",
        json={"tenant_id": "acme", "credentials": {"auth_header_name": "Authorization"}},
    )
    assert res.status_code == 422
    assert "auth_header_value" in res.text


def test_clear_credentials_resets_auth_status(client: TestClient) -> None:
    client.put(
        "/api/connectors/email_slack/configure",
        json={
            "tenant_id": "acme",
            "credentials": {"channel": "slack", "token": "xoxb-secret"},
        },
    )
    cleared = client.delete(
        "/api/connectors/email_slack/credentials",
        params={"tenant_id": "acme"},
    )
    assert cleared.status_code == 200
    body = cleared.json()
    assert body["auth_status"] == "not_configured"
    assert body["has_secret"] is False
    assert "xoxb-secret" not in cleared.text


def test_unknown_connector_type_404(client: TestClient) -> None:
    res = client.get("/api/connectors/crm", params={"tenant_id": "acme"})
    assert res.status_code == 404
