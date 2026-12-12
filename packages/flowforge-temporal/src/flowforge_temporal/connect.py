"""Connect a temporalio Client using validated Cloud config."""

from __future__ import annotations

from temporalio.client import Client, TLSConfig

from flowforge_temporal.config import AuthMode, TemporalConfig, load_temporal_config


async def connect_temporal_client(
    config: TemporalConfig | None = None,
) -> Client:
    """
    Connect to Temporal Cloud (or compatible endpoint) using env-backed config.

    Raises TemporalConfigError when credentials/settings are missing.
    Propagates temporalio connection errors after config validation succeeds.
    """
    cfg = config or load_temporal_config()

    if cfg.auth_mode is AuthMode.API_KEY:
        assert cfg.api_key is not None
        return await Client.connect(
            cfg.address,
            namespace=cfg.namespace,
            api_key=cfg.api_key,
        )

    assert cfg.client_cert_path is not None
    assert cfg.client_key_path is not None
    client_cert = cfg.client_cert_path.read_bytes()
    client_key = cfg.client_key_path.read_bytes()
    server_root_ca = (
        cfg.server_root_ca_path.read_bytes()
        if cfg.server_root_ca_path is not None
        else None
    )
    return await Client.connect(
        cfg.address,
        namespace=cfg.namespace,
        tls=TLSConfig(
            client_cert=client_cert,
            client_private_key=client_key,
            server_root_ca_cert=server_root_ca,
        ),
    )
