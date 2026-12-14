"""Secret store for connector credentials (never Temporal payloads / Visibility)."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import uuid
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from app.models import SecretRecord

# Env key for Fernet url-safe base64 key, or any passphrase (derived via SHA-256).
SECRET_STORE_KEY_ENV = "SECRET_STORE_KEY"


class SecretStoreError(RuntimeError):
    """Raised when encryption/decryption or lookup fails."""


def _derive_key(passphrase: str) -> bytes:
    digest = hashlib.sha256(passphrase.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def _fernet() -> Fernet:
    raw = os.environ.get(SECRET_STORE_KEY_ENV, "").strip()
    if not raw:
        # Local/dev fallback — not for production.
        return Fernet(_derive_key("flowforge-local-dev-secret-store"))
    try:
        # Prefer a real Fernet key (44 url-safe base64 chars).
        return Fernet(raw.encode("utf-8"))
    except (ValueError, TypeError):
        return Fernet(_derive_key(raw))


def put_secret(
    db: Session,
    *,
    tenant_id: str,
    name: str,
    payload: dict[str, Any],
    secret_id: uuid.UUID | None = None,
) -> SecretRecord:
    """
    Encrypt and persist a credential payload.

    Returns the SecretRecord whose id is the SecretRef used by ConnectorInstance.
    Never log or return plaintext outside this module / Activity fetch helpers.
    """
    f = _fernet()
    plaintext = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ciphertext = f.encrypt(plaintext).decode("utf-8")

    row: SecretRecord | None = None
    if secret_id is not None:
        row = db.get(SecretRecord, secret_id)
        if row is not None and row.tenant_id != tenant_id:
            raise SecretStoreError("secret tenant mismatch")

    if row is None:
        row = SecretRecord(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            name=name,
            ciphertext=ciphertext,
        )
        db.add(row)
    else:
        row.name = name
        row.ciphertext = ciphertext

    db.flush()
    return row


def get_secret_payload(db: Session, secret_id: uuid.UUID) -> dict[str, Any]:
    """Decrypt a secret for Activity use — never expose via BFF responses."""
    row = db.get(SecretRecord, secret_id)
    if row is None:
        raise SecretStoreError(f"secret not found: {secret_id}")
    f = _fernet()
    try:
        raw = f.decrypt(row.ciphertext.encode("utf-8"))
    except InvalidToken as exc:
        raise SecretStoreError("secret decrypt failed") from exc
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise SecretStoreError("secret payload must be an object")
    return data


def delete_secret(db: Session, secret_id: uuid.UUID) -> None:
    row = db.get(SecretRecord, secret_id)
    if row is not None:
        db.delete(row)
        db.flush()
