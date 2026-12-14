"""Static MVP connector pack metadata (extensible toward marketplace later)."""

from __future__ import annotations

from typing import Any, Literal, TypedDict

ConnectorTypeId = Literal["http", "webhook", "email_slack", "python_sandbox"]
AuthMode = Literal["credentials", "optional", "none"]


class FieldSpec(TypedDict):
    key: str
    label: str
    secret: bool
    input: Literal["text", "password", "url"]
    required: bool
    placeholder: str


class ConnectorTypeDef(TypedDict):
    type: ConnectorTypeId
    title: str
    description: str
    activity_name: str
    auth_mode: AuthMode
    fields: list[FieldSpec]


MVP_PACK: list[ConnectorTypeDef] = [
    {
        "type": "http",
        "title": "HTTP",
        "description": "Outbound HTTP requests with retry presets; secret headers from the store.",
        "activity_name": "http_request",
        "auth_mode": "credentials",
        "fields": [
            {
                "key": "auth_header_name",
                "label": "Header name",
                "secret": False,
                "input": "text",
                "required": False,
                "placeholder": "Authorization",
            },
            {
                "key": "auth_header_value",
                "label": "Header value",
                "secret": True,
                "input": "password",
                "required": True,
                "placeholder": "Bearer …",
            },
        ],
    },
    {
        "type": "webhook",
        "title": "Webhook",
        "description": "Inbound webhook trigger; optional signing secret for request verification.",
        "activity_name": "webhook_inbound",
        "auth_mode": "optional",
        "fields": [
            {
                "key": "signing_secret",
                "label": "Signing secret",
                "secret": True,
                "input": "password",
                "required": False,
                "placeholder": "Optional HMAC secret",
            },
        ],
    },
    {
        "type": "email_slack",
        "title": "Email / Slack notify",
        "description": "Send email or Slack notifications from a Python Activity.",
        "activity_name": "notify",
        "auth_mode": "credentials",
        "fields": [
            {
                "key": "channel",
                "label": "Channel",
                "secret": False,
                "input": "text",
                "required": True,
                "placeholder": "slack or email",
            },
            {
                "key": "token",
                "label": "API token / SMTP password",
                "secret": True,
                "input": "password",
                "required": True,
                "placeholder": "Secret token",
            },
        ],
    },
    {
        "type": "python_sandbox",
        "title": "Python sandbox",
        "description": "Sandboxed Script node Activity (timeouts/memory; no network/fs).",
        "activity_name": "python_sandbox",
        "auth_mode": "none",
        "fields": [],
    },
]

_BY_TYPE: dict[str, ConnectorTypeDef] = {c["type"]: c for c in MVP_PACK}


def list_mvp_pack() -> list[ConnectorTypeDef]:
    return list(MVP_PACK)


def get_connector_type(connector_type: str) -> ConnectorTypeDef | None:
    return _BY_TYPE.get(connector_type)


def public_fields(defn: ConnectorTypeDef) -> list[dict[str, Any]]:
    """Field specs safe for the SPA (no secrets)."""
    return [
        {
            "key": f["key"],
            "label": f["label"],
            "secret": f["secret"],
            "input": f["input"],
            "required": f["required"],
            "placeholder": f["placeholder"],
        }
        for f in defn["fields"]
    ]
