"""Connector/side-effect Activities. Workflow code stays deterministic."""

from __future__ import annotations

import asyncio
import json
import smtplib
from email.message import EmailMessage
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from temporalio import activity
from temporalio.exceptions import ApplicationError

from flowforge_worker.secrets import SecretResolveError, resolve_connector_secret
from flowforge_worker.human_tasks_db import complete_task, create_open_task


def _heartbeat(detail: str) -> None:
    """Heartbeat when inside a Temporal Activity; no-op for direct unit calls."""
    try:
        activity.heartbeat(detail)
    except RuntimeError:
        return



@activity.defn(name="noop")
async def noop_activity() -> str:
    """MVP placeholder Activity — proves Worker registration + execution."""
    activity.logger.info("noop activity running")
    return "noop-ok"


@activity.defn(name="durable_noop")
async def durable_noop_activity(hold_seconds: float = 0.0) -> str:
    """
    Noop that can hold long enough to survive a Worker restart mid-Activity.

    Used by critical-path restart tests; production paths use noop_activity.
    """
    if hold_seconds > 0:
        _heartbeat("holding")
        await asyncio.sleep(hold_seconds)
    return "durable-noop-ok"


def _merge_http_secret_headers(
    header_map: dict[str, str], params: dict[str, Any]
) -> None:
    """Fetch catalog HTTP credentials into headers — never log values."""
    if not params.get("use_connector_secret"):
        return
    tenant_id = str(params.get("tenant_id") or "")
    if not tenant_id:
        raise ApplicationError(
            "use_connector_secret requires tenant_id",
            non_retryable=True,
        )
    try:
        secrets = resolve_connector_secret(tenant_id, "http")
    except SecretResolveError as exc:
        raise ApplicationError(str(exc), non_retryable=True) from exc

    name = str(secrets.get("auth_header_name") or "Authorization").strip() or "Authorization"
    value = secrets.get("auth_header_value")
    if value:
        header_map[name] = str(value)


@activity.defn(name="http_request")
async def http_request_activity(params: dict[str, Any]) -> dict[str, Any]:
    """
    Perform an outbound HTTP request (G2 HTTP node).

    Secret headers are fetched from the connector secret store inside this
    Activity — never from Workflow payloads or Search Attributes.
    Retryable failures raise so Temporal RetryPolicy presets can apply.
    """
    method = str(params.get("method") or "GET").upper()
    url = str(params.get("url") or "")
    if not url:
        raise ApplicationError("http_request requires url", non_retryable=True)

    headers = params.get("headers") or {}
    if not isinstance(headers, dict):
        headers = {}
    header_map = {str(k): str(v) for k, v in headers.items()}
    _merge_http_secret_headers(header_map, params)

    body = params.get("body")
    data: bytes | None = None
    if body is not None and method not in {"GET", "HEAD"}:
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode("utf-8")
            header_map.setdefault("Content-Type", "application/json")
        elif isinstance(body, str):
            data = body.encode("utf-8")
        elif isinstance(body, bytes):
            data = body

    # Safe log — never include Authorization / secret header values.
    activity.logger.info("http_request %s %s", method, url)
    _heartbeat("requesting")

    def _do_request() -> dict[str, Any]:
        request = Request(url=url, data=data, headers=header_map, method=method)
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read(64_000)
                charset = response.headers.get_content_charset() or "utf-8"
                text = raw.decode(charset, errors="replace")
                return {
                    "ok": 200 <= response.status < 300,
                    "status_code": response.status,
                    "url": url,
                    "method": method,
                    "body": text,
                    "secret_header_applied": bool(params.get("use_connector_secret")),
                }
        except HTTPError as exc:
            raw = exc.read(64_000) if exc.fp is not None else b""
            text = raw.decode("utf-8", errors="replace")
            # 5xx → retryable; 4xx → return failure without retry spam.
            if 500 <= int(exc.code) < 600:
                raise ApplicationError(
                    f"HTTP {exc.code} from upstream",
                    non_retryable=False,
                ) from exc
            return {
                "ok": False,
                "status_code": exc.code,
                "url": url,
                "method": method,
                "body": text,
                "error": str(exc.reason),
                "secret_header_applied": bool(params.get("use_connector_secret")),
            }
        except URLError as exc:
            raise ApplicationError(
                f"HTTP transport error: {exc.reason}",
                non_retryable=False,
            ) from exc

    return await asyncio.to_thread(_do_request)

@activity.defn(name="create_human_task")
async def create_human_task_activity(params: dict[str, Any]) -> dict[str, Any]:
    """Create inbox projection row(s) when interpreter enters HumanApproval."""
    activity.logger.info(
        "create_human_task workflow=%s node=%s",
        params.get("workflow_id"),
        params.get("node_id"),
    )
    return await asyncio.to_thread(create_open_task, params)


@activity.defn(name="complete_human_task")
async def complete_human_task_activity(params: dict[str, Any]) -> dict[str, Any]:
    """Mark inbox task completed with actor + timestamp audit."""
    activity.logger.info(
        "complete_human_task task=%s actor=%s",
        params.get("task_id"),
        params.get("actor_id"),
    )
    return await asyncio.to_thread(complete_task, params)

def _slack_deliver(
    *,
    token_or_webhook: str,
    message: str,
    channel: str | None,
) -> dict[str, Any]:
    """Send Slack notification via incoming webhook URL or chat.postMessage."""
    payload: dict[str, Any]
    if token_or_webhook.startswith("http://") or token_or_webhook.startswith(
        "https://"
    ):
        url = token_or_webhook
        payload = {"text": message}
        if channel:
            payload["channel"] = channel
        headers = {"Content-Type": "application/json"}
    else:
        url = "https://slack.com/api/chat.postMessage"
        payload = {"text": message}
        if channel:
            payload["channel"] = channel
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token_or_webhook}",
        }

    data = json.dumps(payload).encode("utf-8")
    request = Request(url=url, data=data, headers=headers, method="POST")
    with urlopen(request, timeout=30) as response:
        raw = response.read(64_000)
        text = raw.decode("utf-8", errors="replace")
        ok = 200 <= response.status < 300
        return {
            "ok": ok,
            "status_code": response.status,
            "channel": "slack",
            "body": text,
        }


def _email_deliver(
    *,
    smtp_host: str,
    smtp_port: int,
    username: str | None,
    password: str,
    mail_from: str,
    mail_to: str,
    subject: str,
    body: str,
) -> dict[str, Any]:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mail_from
    msg["To"] = mail_to
    msg.set_content(body)

    with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as smtp:
        smtp.ehlo()
        try:
            smtp.starttls()
            smtp.ehlo()
        except smtplib.SMTPException:
            pass
        if username:
            smtp.login(username, password)
        smtp.send_message(msg)

    return {
        "ok": True,
        "channel": "email",
        "to": mail_to,
        "from": mail_from,
        "subject": subject,
    }


@activity.defn(name="notify")
async def notify_activity(params: dict[str, Any]) -> dict[str, Any]:
    """
    Send email or Slack notification (G2).

    Auth material is loaded from the ``email_slack`` connector secret store —
    never from Workflow args / Visibility.
    """
    channel = str(params.get("channel") or "slack").strip().lower()
    message = str(params.get("message") or "")
    recipient = str(params.get("to") or params.get("recipient") or "")
    subject = str(params.get("subject") or "Flowforge notification")

    secrets: dict[str, Any] = {}
    if params.get("use_connector_secret"):
        tenant_id = str(params.get("tenant_id") or "")
        if not tenant_id:
            raise ApplicationError(
                "use_connector_secret requires tenant_id",
                non_retryable=True,
            )
        try:
            secrets = resolve_connector_secret(tenant_id, "email_slack")
        except SecretResolveError as exc:
            raise ApplicationError(str(exc), non_retryable=True) from exc

    # Prefer connector channel when configured.
    secret_channel = str(secrets.get("channel") or "").strip().lower()
    if secret_channel in {"slack", "email"}:
        channel = secret_channel

    activity.logger.info("notify channel=%s", channel)
    _heartbeat("notifying")

    try:
        if channel == "slack":
            token = str(secrets.get("token") or params.get("webhook_url") or "")
            if not token:
                raise ApplicationError(
                    "Slack notify requires connector token/webhook",
                    non_retryable=True,
                )
            result = await asyncio.to_thread(
                _slack_deliver,
                token_or_webhook=token,
                message=message,
                channel=recipient or None,
            )
            if not result.get("ok"):
                raise ApplicationError(
                    f"Slack notify failed: {result.get('status_code')}",
                    non_retryable=False,
                )
            return result

        if channel == "email":
            smtp_host = str(secrets.get("smtp_host") or params.get("smtp_host") or "")
            smtp_port = int(secrets.get("smtp_port") or params.get("smtp_port") or 587)
            password = str(secrets.get("token") or secrets.get("smtp_password") or "")
            username = str(secrets.get("smtp_username") or secrets.get("username") or "")
            mail_from = str(
                secrets.get("from") or params.get("from") or "noreply@flowforge.local"
            )
            if not recipient:
                raise ApplicationError(
                    "email notify requires 'to' recipient",
                    non_retryable=True,
                )
            if not smtp_host or not password:
                raise ApplicationError(
                    "email notify requires smtp_host + password in secret store",
                    non_retryable=True,
                )
            return await asyncio.to_thread(
                _email_deliver,
                smtp_host=smtp_host,
                smtp_port=smtp_port,
                username=username or None,
                password=password,
                mail_from=mail_from,
                mail_to=recipient,
                subject=subject,
                body=message,
            )

        raise ApplicationError(
            f"unsupported notify channel: {channel}",
            non_retryable=True,
        )
    except ApplicationError:
        raise
    except (HTTPError, URLError, OSError, smtplib.SMTPException) as exc:
        raise ApplicationError(
            f"notify delivery failed: {exc}",
            non_retryable=False,
        ) from exc
