"""Critical-path B2: Manual → HTTP → End completes on the Python Worker."""

from __future__ import annotations

import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from flowforge_ir import compile_draft_to_ir
from flowforge_temporal.search_attributes import (
    CUSTOM_SEARCH_ATTRIBUTE_KEYS,
    FLOW_VERSION_KEY,
)
from flowforge_temporal.start import start_flowforge_flow
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from flowforge_worker.activities import (
    durable_noop_activity,
    http_request_activity,
    noop_activity,
)
from flowforge_worker.workflows import FlowforgeFlow

TASK_QUEUE = "flowforge-b2-linear"


class _OkHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = b'{"ok":true}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        return


@pytest.fixture()
def local_http_url() -> str:
    server = HTTPServer(("127.0.0.1", 0), _OkHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}/demo"
    finally:
        server.shutdown()
        thread.join(timeout=5)


@pytest.mark.asyncio
async def test_manual_http_end_demo_completes(local_http_url: str) -> None:
    ir = compile_draft_to_ir(
        {
            "nodes": [
                {"id": "n1", "type": "Manual", "data": {"label": "Start"}},
                {
                    "id": "n2",
                    "type": "HTTP",
                    "data": {"method": "GET", "url": local_http_url},
                },
                {"id": "n3", "type": "End"},
            ],
            "edges": [
                {"id": "e1", "source": "n1", "target": "n2"},
                {"id": "e2", "source": "n2", "target": "n3"},
            ],
        }
    )

    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=[noop_activity, durable_noop_activity, http_request_activity],
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=f"wf-b2-{uuid.uuid4().hex[:10]}",
                tenant_id="acme",
                flow_id="flow-b2",
                flow_version="1",
                ir=ir,
            )
            desc = await handle.describe()
            result = await handle.result()

    assert desc.typed_search_attributes.get(FLOW_VERSION_KEY) == "1"
    assert result["status"] == "completed"
    assert [s["type"] for s in result["steps"]] == ["Manual", "HTTP", "End"]
    assert result["http_results"][0]["ok"] is True
    assert result["http_results"][0]["status_code"] == 200


@pytest.mark.asyncio
async def test_linear_wait_then_end_completes() -> None:
    ir = compile_draft_to_ir(
        {
            "nodes": [
                {"id": "a", "type": "Manual"},
                {"id": "b", "type": "Wait", "config": {"duration_seconds": 0.01}},
                {"id": "c", "type": "End"},
            ],
            "edges": [
                {"source": "a", "target": "b"},
                {"source": "b", "target": "c"},
            ],
        }
    )

    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=[noop_activity, durable_noop_activity, http_request_activity],
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=f"wf-wait-{uuid.uuid4().hex[:8]}",
                tenant_id="acme",
                flow_id="flow-wait",
                flow_version="2",
                ir=ir,
            )
            result = await handle.result()

    assert result["status"] == "completed"
    assert [s["type"] for s in result["steps"]] == ["Manual", "Wait", "End"]
