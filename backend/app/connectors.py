"""Connectors catalog API — MVP pack + secret-store-backed configure (G1)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.connector_catalog import get_connector_type, list_mvp_pack, public_fields
from app.db import get_db
from app.models import ConnectorInstance
from app.schemas import ConfigureConnectorBody, ConnectorCatalogItem, ConnectorFieldOut
from app.secret_store import (
    SecretStoreError,
    delete_secret,
    get_secret_payload,
    put_secret,
)

router = APIRouter(prefix="/api/connectors", tags=["connectors"])


def _instance_map(
    db: Session, tenant_id: str
) -> dict[str, ConnectorInstance]:
    rows = (
        db.query(ConnectorInstance)
        .filter(ConnectorInstance.tenant_id == tenant_id)
        .all()
    )
    return {row.connector_type: row for row in rows}


def _auth_status_for(
    defn: dict[str, Any], instance: ConnectorInstance | None
) -> str:
    if defn["auth_mode"] == "none":
        return "not_required"
    if instance is None:
        return "not_configured"
    return instance.auth_status


def _to_catalog_item(
    defn: dict[str, Any], instance: ConnectorInstance | None
) -> ConnectorCatalogItem:
    auth_status = _auth_status_for(defn, instance)
    config = dict(instance.config) if instance is not None else {}
    # Never surface credential keys from config even if mis-stored.
    safe_config = {k: v for k, v in config.items() if not str(k).startswith("secret")}
    return ConnectorCatalogItem(
        type=defn["type"],
        title=defn["title"],
        description=defn["description"],
        activity_name=defn["activity_name"],
        auth_mode=defn["auth_mode"],
        auth_status=auth_status,  # type: ignore[arg-type]
        instance_id=instance.id if instance else None,
        secret_ref=instance.secret_ref if instance else None,
        has_secret=bool(instance and instance.secret_ref),
        config=safe_config,
        fields=[ConnectorFieldOut(**f) for f in public_fields(defn)],
    )


def _split_credentials(
    defn: dict[str, Any], credentials: dict[str, str], config: dict[str, Any]
) -> tuple[dict[str, str], dict[str, Any]]:
    """Separate secret field values from non-secret config."""
    secret_keys = {f["key"] for f in defn["fields"] if f["secret"]}
    public_keys = {f["key"] for f in defn["fields"] if not f["secret"]}

    secret_payload: dict[str, str] = {}
    public_config = dict(config)

    for key, value in credentials.items():
        if key in secret_keys:
            if value:
                secret_payload[key] = value
        elif key in public_keys:
            public_config[key] = value
        else:
            # Unknown keys with values treated as secret to be safe.
            if value:
                secret_payload[key] = value

    return secret_payload, public_config


@router.get("", response_model=list[ConnectorCatalogItem])
def list_connectors(
    tenant_id: str = Query(default="acme", min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> list[ConnectorCatalogItem]:
    """List MVP connector pack with configure metadata and auth status."""
    instances = _instance_map(db, tenant_id)
    return [_to_catalog_item(defn, instances.get(defn["type"])) for defn in list_mvp_pack()]


@router.get("/{connector_type}", response_model=ConnectorCatalogItem)
def get_connector(
    connector_type: str,
    tenant_id: str = Query(default="acme", min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> ConnectorCatalogItem:
    defn = get_connector_type(connector_type)
    if defn is None:
        raise HTTPException(status_code=404, detail="Unknown connector type")
    instance = (
        db.query(ConnectorInstance)
        .filter(
            ConnectorInstance.tenant_id == tenant_id,
            ConnectorInstance.connector_type == connector_type,
        )
        .one_or_none()
    )
    return _to_catalog_item(defn, instance)


@router.put("/{connector_type}/configure", response_model=ConnectorCatalogItem)
def configure_connector(
    connector_type: str,
    body: ConfigureConnectorBody,
    db: Session = Depends(get_db),
) -> ConnectorCatalogItem:
    """
    Save credentials in the secret store and upsert ConnectorInstance.

    Response never includes credential plaintext. Secrets are not written to
    Temporal payloads or Search Attributes.
    """
    defn = get_connector_type(connector_type)
    if defn is None:
        raise HTTPException(status_code=404, detail="Unknown connector type")

    if defn["auth_mode"] == "none":
        instance = (
            db.query(ConnectorInstance)
            .filter(
                ConnectorInstance.tenant_id == body.tenant_id,
                ConnectorInstance.connector_type == connector_type,
            )
            .one_or_none()
        )
        if instance is None:
            instance = ConnectorInstance(
                id=uuid.uuid4(),
                tenant_id=body.tenant_id,
                connector_type=connector_type,
                auth_status="not_required",
                config={},
            )
            db.add(instance)
        else:
            instance.auth_status = "not_required"
        db.commit()
        db.refresh(instance)
        return _to_catalog_item(defn, instance)

    secret_payload, public_config = _split_credentials(
        defn, body.credentials, body.config
    )

    required_secret = [
        f["key"] for f in defn["fields"] if f["secret"] and f["required"]
    ]
    instance = (
        db.query(ConnectorInstance)
        .filter(
            ConnectorInstance.tenant_id == body.tenant_id,
            ConnectorInstance.connector_type == connector_type,
        )
        .one_or_none()
    )

    # Allow re-save without retyping secrets when already configured.
    if required_secret and not all(secret_payload.get(k) for k in required_secret):
        if instance is None or instance.secret_ref is None:
            raise HTTPException(
                status_code=422,
                detail=f"Missing required credentials: {', '.join(required_secret)}",
            )
        # Keep existing secret; merge non-secret config only.
        instance.config = public_config
        instance.auth_status = "configured"
        db.commit()
        db.refresh(instance)
        return _to_catalog_item(defn, instance)

    if defn["auth_mode"] == "optional" and not secret_payload:
        if instance is None:
            instance = ConnectorInstance(
                id=uuid.uuid4(),
                tenant_id=body.tenant_id,
                connector_type=connector_type,
                auth_status="not_configured",
                config=public_config,
            )
            db.add(instance)
        else:
            instance.config = public_config
        db.commit()
        db.refresh(instance)
        return _to_catalog_item(defn, instance)

    try:
        secret_row = put_secret(
            db,
            tenant_id=body.tenant_id,
            name=f"connector:{connector_type}",
            payload=secret_payload,
            secret_id=instance.secret_ref if instance else None,
        )
    except SecretStoreError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if instance is None:
        instance = ConnectorInstance(
            id=uuid.uuid4(),
            tenant_id=body.tenant_id,
            connector_type=connector_type,
            auth_status="configured",
            secret_ref=secret_row.id,
            config=public_config,
        )
        db.add(instance)
    else:
        instance.secret_ref = secret_row.id
        instance.auth_status = "configured"
        instance.config = public_config

    db.commit()
    db.refresh(instance)
    return _to_catalog_item(defn, instance)


@router.delete("/{connector_type}/credentials", response_model=ConnectorCatalogItem)
def clear_connector_credentials(
    connector_type: str,
    tenant_id: str = Query(default="acme", min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> ConnectorCatalogItem:
    """Remove stored credentials; catalog row remains with not_configured status."""
    defn = get_connector_type(connector_type)
    if defn is None:
        raise HTTPException(status_code=404, detail="Unknown connector type")

    instance = (
        db.query(ConnectorInstance)
        .filter(
            ConnectorInstance.tenant_id == tenant_id,
            ConnectorInstance.connector_type == connector_type,
        )
        .one_or_none()
    )
    if instance is None:
        return _to_catalog_item(defn, None)

    if instance.secret_ref is not None:
        delete_secret(db, instance.secret_ref)
        instance.secret_ref = None

    if defn["auth_mode"] == "none":
        instance.auth_status = "not_required"
    else:
        instance.auth_status = "not_configured"

    db.commit()
    db.refresh(instance)
    return _to_catalog_item(defn, instance)


def resolve_connector_secrets(
    db: Session, *, tenant_id: str, connector_type: str
) -> dict[str, Any]:
    """
    Activity helper: fetch decrypted credentials by ConnectorInstance SecretRef.

    Must only be called from Workers/Activities — never serialize into Workflow
    args, Search Attributes, or Visibility.
    """
    instance = (
        db.query(ConnectorInstance)
        .filter(
            ConnectorInstance.tenant_id == tenant_id,
            ConnectorInstance.connector_type == connector_type,
        )
        .one_or_none()
    )
    if instance is None or instance.secret_ref is None:
        return {}
    return get_secret_payload(db, instance.secret_ref)
