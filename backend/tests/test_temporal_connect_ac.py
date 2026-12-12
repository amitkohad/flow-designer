"""Critical-path BFF Temporal routes (A2)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_temporal_config_missing_credentials_is_clear_503(
    monkeypatch,
) -> None:
    monkeypatch.delenv("TEMPORAL_ADDRESS", raising=False)
    monkeypatch.delenv("TEMPORAL_NAMESPACE", raising=False)
    monkeypatch.delenv("TEMPORAL_API_KEY", raising=False)
    monkeypatch.delenv("TEMPORAL_AUTH_MODE", raising=False)
    monkeypatch.delenv("TEMPORAL_TLS_CLIENT_CERT_PATH", raising=False)
    monkeypatch.delenv("TEMPORAL_TLS_CLIENT_KEY_PATH", raising=False)

    response = client.get("/api/temporal/config")
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert "silent fallback" in detail.lower()
    assert "TEMPORAL_ADDRESS" in detail
