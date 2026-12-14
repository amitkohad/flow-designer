"""Resolve connector credentials for Activities (never Workflow / Visibility)."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import uuid
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

SECRET_STORE_KEY_ENV = "SECRET_STORE_KEY"
DEFAULT_DATABASE_URL = "postgresql+psycopg://flowforge:flowforge@127.0.0.1:5432/flowforge"

# Test-only override: Activity unit tests inject payloads without Postgres.
_TEST_SECRETS: dict[tuple[str, str], dict[str, Any]] = {}


class SecretResolveError(RuntimeError):
    """Raised when connector secrets cannot be loaded."""


def _derive_key(passphrase: str) -> bytes:
    digest = hashlib.sha256(passphrase.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def _fernet() -> Fernet:
    raw = os.environ.get(SECRET_STORE_KEY_ENV, "").strip()
    if not raw:
        return Fernet(_derive_key("flowforge-local-dev-secret-store"))
    try:
        return Fernet(raw.encode("utf-8"))
    except (ValueError, TypeError):
        return Fernet(_derive_key(raw))


def set_test_secret(tenant_id: str, connector_type: str, payload: dict[str, Any]) -> None:
    """Install an in-memory secret for unit/integration tests."""
    _TEST_SECRETS[(tenant_id, connector_type)] = dict(payload)


def clear_test_secrets() -> None:
    _TEST_SECRETS.clear()


def resolve_connector_secret(tenant_id: str, connector_type: str) -> dict[str, Any]:
    """
    Decrypt connector credentials for ``tenant_id`` / ``connector_type``.

    Prefers in-memory test overrides, else reads Postgres ``connector_instances``
    + ``secrets`` (same tables as the BFF secret store).
    """
    if not tenant_id or not connector_type:
        return {}

    cached = _TEST_SECRETS.get((tenant_id, connector_type))
    if cached is not None:
        return dict(cached)

    database_url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    try:
        from sqlalchemy import create_engine, text
    except ImportError as exc:  # pragma: no cover
        raise SecretResolveError("sqlalchemy required to resolve connector secrets") from exc

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT s.ciphertext
                    FROM connector_instances ci
                    JOIN secrets s ON s.id = ci.secret_ref
                    WHERE ci.tenant_id = :tenant_id
                      AND ci.connector_type = :connector_type
                      AND ci.secret_ref IS NOT NULL
                    LIMIT 1
                    """
                ),
                {"tenant_id": tenant_id, "connector_type": connector_type},
            ).one_or_none()
    finally:
        engine.dispose()

    if row is None:
        return {}

    ciphertext = row[0]
    try:
        raw = _fernet().decrypt(str(ciphertext).encode("utf-8"))
    except InvalidToken as exc:
        raise SecretResolveError("secret decrypt failed") from exc

    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise SecretResolveError("secret payload must be an object")
    return data


def resolve_secret_ref(secret_ref: str | uuid.UUID) -> dict[str, Any]:
    """Decrypt a secret by primary key (SecretRef)."""
    secret_id = str(secret_ref)
    database_url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    from sqlalchemy import create_engine, text

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT ciphertext FROM secrets WHERE id = CAST(:id AS uuid)"),
                {"id": secret_id},
            ).one_or_none()
    finally:
        engine.dispose()

    if row is None:
        raise SecretResolveError(f"secret not found: {secret_id}")
    try:
        raw = _fernet().decrypt(str(row[0]).encode("utf-8"))
    except InvalidToken as exc:
        raise SecretResolveError("secret decrypt failed") from exc
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise SecretResolveError("secret payload must be an object")
    return data
