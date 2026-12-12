"""Critical-path tests for A2 Temporal config + connect wiring."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from flowforge_temporal.config import (
    AuthMode,
    TemporalConfigError,
    load_temporal_config,
)
from flowforge_temporal.connect import connect_temporal_client


def test_missing_credentials_raises_clear_error() -> None:
    with pytest.raises(TemporalConfigError, match="No silent fallback"):
        load_temporal_config(
            {
                "TEMPORAL_ADDRESS": "ns.account.tmprl.cloud:7233",
                "TEMPORAL_NAMESPACE": "ns.account",
            }
        )


def test_api_key_happy_path_config() -> None:
    cfg = load_temporal_config(
        {
            "TEMPORAL_ADDRESS": "ns.account.tmprl.cloud:7233",
            "TEMPORAL_NAMESPACE": "ns.account",
            "TEMPORAL_API_KEY": "test-key",
        }
    )
    assert cfg.auth_mode is AuthMode.API_KEY
    assert cfg.api_key == "test-key"
    assert "test-key" not in str(cfg.public_dict())


@pytest.mark.asyncio
async def test_connect_uses_api_key() -> None:
    cfg = load_temporal_config(
        {
            "TEMPORAL_ADDRESS": "ns.account.tmprl.cloud:7233",
            "TEMPORAL_NAMESPACE": "ns.account",
            "TEMPORAL_API_KEY": "test-key",
        }
    )
    fake = object()
    with patch(
        "flowforge_temporal.connect.Client.connect",
        new_callable=AsyncMock,
        return_value=fake,
    ) as connect:
        client = await connect_temporal_client(cfg)

    assert client is fake
    connect.assert_awaited_once_with(
        "ns.account.tmprl.cloud:7233",
        namespace="ns.account",
        api_key="test-key",
    )


def test_mtls_requires_both_cert_and_key(tmp_path: Path) -> None:
    cert = tmp_path / "client.pem"
    cert.write_text("cert")
    with pytest.raises(TemporalConfigError, match="TEMPORAL_TLS_CLIENT_KEY_PATH"):
        load_temporal_config(
            {
                "TEMPORAL_ADDRESS": "ns.account.tmprl.cloud:7233",
                "TEMPORAL_NAMESPACE": "ns.account",
                "TEMPORAL_AUTH_MODE": "mtls",
                "TEMPORAL_TLS_CLIENT_CERT_PATH": str(cert),
            }
        )
