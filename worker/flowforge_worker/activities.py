"""Connector/side-effect Activities. Workflow code stays deterministic."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from temporalio import activity

from flowforge_worker.human_tasks_db import complete_task, create_open_task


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
        activity.heartbeat("holding")
        await asyncio.sleep(hold_seconds)
    return "durable-noop-ok"


@activity.defn(name="http_request")
async def http_request_activity(params: dict[str, Any]) -> dict[str, Any]:
    """
    Perform an outbound HTTP request (B2 HTTP node).

    Secrets must not be logged or placed in Search Attributes.
    """
    method = str(params.get("method") or "GET").upper()
    url = str(params.get("url") or "")
    if not url:
        raise ValueError("http_request requires url")

    headers = params.get("headers") or {}
    if not isinstance(headers, dict):
        headers = {}
    header_map = {str(k): str(v) for k, v in headers.items()}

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

    activity.logger.info("http_request %s %s", method, url)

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
                }
        except HTTPError as exc:
            raw = exc.read(64_000) if exc.fp is not None else b""
            text = raw.decode("utf-8", errors="replace")
            return {
                "ok": False,
                "status_code": exc.code,
                "url": url,
                "method": method,
                "body": text,
                "error": str(exc.reason),
            }
        except URLError as exc:
            return {
                "ok": False,
                "status_code": 0,
                "url": url,
                "method": method,
                "body": "",
                "error": str(exc.reason),
            }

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
