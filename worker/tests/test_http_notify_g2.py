"""G2 critical path: HTTP retry + secret headers; Slack/email notify Activities."""

from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock, patch

import pytest
from flowforge_ir import compile_draft_to_ir
from flowforge_temporal.search_attributes import CUSTOM_SEARCH_ATTRIBUTE_KEYS
from flowforge_temporal.start import start_flowforge_flow
from temporalio.common import RetryPolicy
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from flowforge_worker.activities import (
    durable_noop_activity,
    http_request_activity,
    noop_activity,
    notify_activity,
)
from flowforge_worker.retry_presets import retry_policy_for_preset
from flowforge_worker.secrets import clear_test_secrets, set_test_secret
from flowforge_worker.workflows import FlowforgeFlow

TASK_QUEUE = "flowforge-g2-connectors"


class _AuthEchoHandler(BaseHTTPRequestHandler):
    """Echo Authorization header; 503 once then 200 for retry demos."""

    fail_once: dict[str, int] = {}

    def do_GET(self) -> None:  # noqa: N802
        auth = self.headers.get("Authorization", "")
        key = self.path
        remaining = _AuthEchoHandler.fail_once.get(key, 0)
        if remaining > 0:
            _AuthEchoHandler.fail_once[key] = remaining - 1
            self.send_response(503)
            self.end_headers()
            return
        body = json.dumps({"ok": True, "authorization": auth}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return


class _SlackWebhookHandler(BaseHTTPRequestHandler):
    last_body: bytes | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        _SlackWebhookHandler.last_body = self.rfile.read(length)
        body = b'{"ok":true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return


@pytest.fixture(autouse=True)
def _clear_secrets() -> None:
    clear_test_secrets()
    _AuthEchoHandler.fail_once.clear()
    _SlackWebhookHandler.last_body = None
    yield
    clear_test_secrets()


@pytest.fixture()
def local_http() -> str:
    server = HTTPServer(("127.0.0.1", 0), _AuthEchoHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)


@pytest.fixture()
def slack_webhook_url() -> str:
    server = HTTPServer(("127.0.0.1", 0), _SlackWebhookHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}/hooks/slack"
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_retry_preset_default_has_three_attempts() -> None:
    policy = retry_policy_for_preset("default")
    assert isinstance(policy, RetryPolicy)
    assert policy.maximum_attempts == 3
    assert retry_policy_for_preset("none").maximum_attempts == 1


@pytest.mark.asyncio
async def test_http_activity_applies_secret_header_from_store(local_http: str) -> None:
    secret_value = "Bearer g2-secret-token"
    set_test_secret(
        "acme",
        "http",
        {"auth_header_name": "Authorization", "auth_header_value": secret_value},
    )
    result = await http_request_activity(
        {
            "method": "GET",
            "url": f"{local_http}/secure",
            "tenant_id": "acme",
            "use_connector_secret": True,
        }
    )
    assert result["ok"] is True
    assert result["secret_header_applied"] is True
    body = json.loads(result["body"])
    assert body["authorization"] == secret_value
    assert "auth_header_value" not in result


@pytest.mark.asyncio
async def test_http_node_run_with_retry_and_secret_header(local_http: str) -> None:
    path = f"/retry-{uuid.uuid4().hex[:8]}"
    _AuthEchoHandler.fail_once[path] = 1
    set_test_secret(
        "acme",
        "http",
        {
            "auth_header_name": "Authorization",
            "auth_header_value": "Bearer retry-secret",
        },
    )
    ir = compile_draft_to_ir(
        {
            "nodes": [
                {"id": "n1", "type": "Manual"},
                {
                    "id": "n2",
                    "type": "HTTP",
                    "data": {
                        "method": "GET",
                        "url": f"{local_http}{path}",
                        "retry_preset": "default",
                        "use_connector_secret": True,
                    },
                },
                {"id": "n3", "type": "End"},
            ],
            "edges": [
                {"source": "n1", "target": "n2"},
                {"source": "n2", "target": "n3"},
            ],
        }
    )
    ir["tenant_id"] = "acme"

    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=[
                noop_activity,
                durable_noop_activity,
                http_request_activity,
                notify_activity,
            ],
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=f"wf-g2-http-{uuid.uuid4().hex[:10]}",
                tenant_id="acme",
                flow_id="flow-g2",
                flow_version="1",
                ir=ir,
            )
            result = await handle.result()

    assert result["status"] == "completed"
    assert result["steps"][1]["retry_preset"] == "default"
    assert result["http_results"][0]["ok"] is True
    assert result["http_results"][0]["secret_header_applied"] is True
    assert "Bearer retry-secret" in result["http_results"][0]["body"]
    blob = json.dumps(result)
    assert "auth_header_value" not in blob


@pytest.mark.asyncio
async def test_notify_slack_activity_sends_webhook(slack_webhook_url: str) -> None:
    set_test_secret(
        "acme",
        "email_slack",
        {"channel": "slack", "token": slack_webhook_url},
    )
    result = await notify_activity(
        {
            "channel": "slack",
            "message": "Vendor approved",
            "to": "#ops",
            "tenant_id": "acme",
            "use_connector_secret": True,
        }
    )
    assert result["ok"] is True
    assert result["channel"] == "slack"
    assert _SlackWebhookHandler.last_body is not None
    payload = json.loads(_SlackWebhookHandler.last_body.decode("utf-8"))
    assert payload["text"] == "Vendor approved"
    assert payload["channel"] == "#ops"


@pytest.mark.asyncio
async def test_notify_email_activity_sends_via_smtp() -> None:
    set_test_secret(
        "acme",
        "email_slack",
        {
            "channel": "email",
            "token": "smtp-password",
            "smtp_host": "smtp.example.test",
            "smtp_port": 587,
            "smtp_username": "flowforge",
            "from": "flowforge@example.test",
        },
    )
    mock_smtp = MagicMock()
    mock_smtp.__enter__.return_value = mock_smtp
    with patch("flowforge_worker.activities.smtplib.SMTP", return_value=mock_smtp):
        result = await notify_activity(
            {
                "channel": "email",
                "message": "Hello from Flowforge",
                "to": "ops@example.test",
                "subject": "G2 notify",
                "tenant_id": "acme",
                "use_connector_secret": True,
            }
        )
    assert result["ok"] is True
    assert result["channel"] == "email"
    assert result["to"] == "ops@example.test"
    mock_smtp.send_message.assert_called_once()
    sent = mock_smtp.send_message.call_args.args[0]
    assert sent["To"] == "ops@example.test"
    assert sent["Subject"] == "G2 notify"


@pytest.mark.asyncio
async def test_notify_step_in_interpreter(slack_webhook_url: str) -> None:
    set_test_secret(
        "acme",
        "email_slack",
        {"channel": "slack", "token": slack_webhook_url},
    )
    ir = compile_draft_to_ir(
        {
            "nodes": [
                {"id": "a", "type": "Manual"},
                {
                    "id": "b",
                    "type": "Notify",
                    "data": {
                        "channel": "slack",
                        "message": "Run finished",
                        "to": "#runs",
                        "use_connector_secret": True,
                    },
                },
                {"id": "c", "type": "End"},
            ],
            "edges": [
                {"source": "a", "target": "b"},
                {"source": "b", "target": "c"},
            ],
        }
    )
    ir["tenant_id"] = "acme"

    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=[
                noop_activity,
                durable_noop_activity,
                http_request_activity,
                notify_activity,
            ],
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=f"wf-g2-notify-{uuid.uuid4().hex[:10]}",
                tenant_id="acme",
                flow_id="flow-g2-notify",
                flow_version="1",
                ir=ir,
            )
            result = await handle.result()

    assert result["status"] == "completed"
    assert [s["type"] for s in result["steps"]] == ["Manual", "Notify", "End"]
    assert result["notify_results"][0]["ok"] is True
    assert _SlackWebhookHandler.last_body is not None
