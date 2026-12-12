"""Temporal Cloud env/config loading with fail-loud validation (A2)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class TemporalConfigError(ValueError):
    """Raised when Temporal connection settings are missing or inconsistent."""


class AuthMode(str, Enum):
    API_KEY = "api_key"
    MTLS = "mtls"


@dataclass(frozen=True)
class TemporalConfig:
    """Non-secret connection settings plus auth material references."""

    address: str
    namespace: str
    auth_mode: AuthMode
    api_key: str | None = None
    client_cert_path: Path | None = None
    client_key_path: Path | None = None
    server_root_ca_path: Path | None = None
    task_queue: str = "flowforge"

    def public_dict(self) -> dict[str, str | bool]:
        """Safe summary for APIs/logs — never includes secret values."""
        return {
            "address": self.address,
            "namespace": self.namespace,
            "auth_mode": self.auth_mode.value,
            "task_queue": self.task_queue,
            "api_key_configured": bool(self.api_key),
            "mtls_cert_configured": self.client_cert_path is not None,
            "mtls_key_configured": self.client_key_path is not None,
        }


def _get(env: Mapping[str, str], name: str) -> str | None:
    value = env.get(name)
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _require(env: Mapping[str, str], name: str) -> str:
    value = _get(env, name)
    if not value:
        raise TemporalConfigError(
            f"Missing required Temporal setting {name}. "
            "Set env vars documented in docs/temporal-cloud.md "
            "(no silent fallback)."
        )
    return value


def load_temporal_config(
    environ: Mapping[str, str] | None = None,
) -> TemporalConfig:
    """
    Load Temporal Cloud settings from the environment.

    Auth selection:
    - TEMPORAL_AUTH_MODE=api_key|mtls when set explicitly
    - otherwise: API key if TEMPORAL_API_KEY is set; else mTLS if cert/key set
    - otherwise: clear TemporalConfigError (no silent local Temporal fallback)
    """
    env: Mapping[str, str] = os.environ if environ is None else environ

    address = _require(env, "TEMPORAL_ADDRESS")
    namespace = _require(env, "TEMPORAL_NAMESPACE")
    task_queue = _get(env, "TEMPORAL_TASK_QUEUE") or "flowforge"

    explicit = (_get(env, "TEMPORAL_AUTH_MODE") or "").lower()
    api_key = _get(env, "TEMPORAL_API_KEY")
    cert_raw = _get(env, "TEMPORAL_TLS_CLIENT_CERT_PATH")
    key_raw = _get(env, "TEMPORAL_TLS_CLIENT_KEY_PATH")
    ca_raw = _get(env, "TEMPORAL_TLS_SERVER_ROOT_CA_PATH")
    cert_path = Path(cert_raw) if cert_raw else None
    key_path = Path(key_raw) if key_raw else None
    ca_path = Path(ca_raw) if ca_raw else None

    if explicit in ("api_key", "apikey", "api-key"):
        mode = AuthMode.API_KEY
    elif explicit in ("mtls", "tls"):
        mode = AuthMode.MTLS
    elif explicit:
        raise TemporalConfigError(
            f"Invalid TEMPORAL_AUTH_MODE={explicit!r}. "
            "Use 'api_key' or 'mtls'."
        )
    elif api_key:
        mode = AuthMode.API_KEY
    elif cert_path or key_path:
        mode = AuthMode.MTLS
    else:
        raise TemporalConfigError(
            "Temporal credentials missing. Set TEMPORAL_API_KEY for API-key "
            "auth, or TEMPORAL_TLS_CLIENT_CERT_PATH and "
            "TEMPORAL_TLS_CLIENT_KEY_PATH for mTLS. "
            "See docs/temporal-cloud.md. No silent fallback."
        )

    if mode is AuthMode.API_KEY:
        if not api_key:
            raise TemporalConfigError(
                "TEMPORAL_AUTH_MODE=api_key requires TEMPORAL_API_KEY."
            )
        return TemporalConfig(
            address=address,
            namespace=namespace,
            auth_mode=mode,
            api_key=api_key,
            task_queue=task_queue,
        )

    if not cert_path or not key_path:
        raise TemporalConfigError(
            "TEMPORAL_AUTH_MODE=mtls requires both "
            "TEMPORAL_TLS_CLIENT_CERT_PATH and TEMPORAL_TLS_CLIENT_KEY_PATH."
        )
    if not cert_path.is_file():
        raise TemporalConfigError(
            f"mTLS client cert not found: {cert_path}"
        )
    if not key_path.is_file():
        raise TemporalConfigError(
            f"mTLS client key not found: {key_path}"
        )
    if ca_path is not None and not ca_path.is_file():
        raise TemporalConfigError(
            f"mTLS server root CA not found: {ca_path}"
        )

    return TemporalConfig(
        address=address,
        namespace=namespace,
        auth_mode=mode,
        client_cert_path=cert_path,
        client_key_path=key_path,
        server_root_ca_path=ca_path,
        task_queue=task_queue,
    )
