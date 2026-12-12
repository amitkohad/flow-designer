"""Interpreter Workflow — linear IR walk (Manual / HTTP / Wait / End)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from flowforge_worker.activities import (
        durable_noop_activity,
        http_request_activity,
        noop_activity,
    )

FLOWFORGE_FLOW_NAME = "FlowforgeFlow"

_NODE_MANUAL = "Manual"
_NODE_HTTP = "HTTP"
_NODE_WAIT = "Wait"
_NODE_END = "End"


@workflow.defn(name=FLOWFORGE_FLOW_NAME)
class FlowforgeFlow:
    """
    Generic interpreter Workflow (constitution II).

    B2: execute linear published IR (Manual → HTTP/Wait → End).
    Legacy empty/stub IR still runs a noop Activity (A4 compat).
    """

    @workflow.run
    async def run(self, ir: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = ir or {}
        hold = float(payload.get("_test_hold_seconds") or 0)
        if hold > 0:
            result = await workflow.execute_activity(
                durable_noop_activity,
                hold,
                start_to_close_timeout=timedelta(seconds=120),
                heartbeat_timeout=timedelta(seconds=30),
            )
            return {
                "status": "completed",
                "activity_result": result,
                "node_count": _node_count(payload),
                "steps": [],
            }

        if _is_linear_ir(payload):
            return await self._run_linear(payload)

        # A4 stub path: empty or non-linear IR still proves Worker registration.
        result = await workflow.execute_activity(
            noop_activity,
            start_to_close_timeout=timedelta(seconds=60),
        )
        return {
            "status": "completed",
            "activity_result": result,
            "node_count": _node_count(payload),
            "steps": [],
        }

    async def _run_linear(self, ir: dict[str, Any]) -> dict[str, Any]:
        nodes = {
            str(n["id"]): n
            for n in ir.get("nodes", [])
            if isinstance(n, dict) and n.get("id") is not None
        }
        outgoing: dict[str, str] = {}
        for edge in ir.get("edges", []) or []:
            if not isinstance(edge, dict):
                continue
            source = edge.get("source")
            target = edge.get("target")
            if isinstance(source, str) and isinstance(target, str):
                outgoing[source] = target

        current = ir.get("entry")
        if not isinstance(current, str) or current not in nodes:
            current = next(
                (nid for nid, n in nodes.items() if n.get("type") == _NODE_MANUAL),
                None,
            )
        if current is None:
            raise ValueError("linear IR missing Manual entry")

        steps: list[dict[str, Any]] = []
        http_results: list[dict[str, Any]] = []

        while current is not None:
            node = nodes[current]
            ntype = str(node.get("type") or "")
            config = node.get("config") if isinstance(node.get("config"), dict) else {}

            if ntype == _NODE_MANUAL:
                steps.append({"id": current, "type": ntype, "status": "started"})
            elif ntype == _NODE_WAIT:
                seconds = float(config.get("duration_seconds") or 0)
                if seconds > 0:
                    await workflow.sleep(seconds)
                steps.append(
                    {
                        "id": current,
                        "type": ntype,
                        "status": "completed",
                        "duration_seconds": seconds,
                    }
                )
            elif ntype == _NODE_HTTP:
                params = {
                    "method": config.get("method") or "GET",
                    "url": config.get("url") or "",
                }
                headers = config.get("headers")
                if isinstance(headers, dict):
                    params["headers"] = headers
                if "body" in config:
                    params["body"] = config["body"]
                http_result = await workflow.execute_activity(
                    http_request_activity,
                    params,
                    start_to_close_timeout=timedelta(seconds=60),
                )
                http_results.append(http_result)
                steps.append(
                    {
                        "id": current,
                        "type": ntype,
                        "status": "completed" if http_result.get("ok") else "failed",
                        "http": {
                            "status_code": http_result.get("status_code"),
                            "ok": http_result.get("ok"),
                        },
                    }
                )
                if not http_result.get("ok"):
                    return {
                        "status": "failed",
                        "node_count": len(nodes),
                        "steps": steps,
                        "http_results": http_results,
                        "failed_node": current,
                    }
            elif ntype == _NODE_END:
                steps.append({"id": current, "type": ntype, "status": "completed"})
                return {
                    "status": "completed",
                    "node_count": len(nodes),
                    "steps": steps,
                    "http_results": http_results,
                }
            else:
                raise ValueError(f"unsupported node type in linear IR: {ntype}")

            current = outgoing.get(current)

        return {
            "status": "failed",
            "node_count": len(nodes),
            "steps": steps,
            "http_results": http_results,
            "error": "linear IR ended without End node",
        }


def _node_count(payload: dict[str, Any]) -> int:
    nodes = payload.get("nodes")
    return len(nodes) if isinstance(nodes, list) else 0


def _is_linear_ir(payload: dict[str, Any]) -> bool:
    schema = payload.get("schema")
    nodes = payload.get("nodes")
    if schema == "flowforge.ir.v0" and isinstance(nodes, list) and nodes:
        return True
    if not isinstance(nodes, list) or not nodes:
        return False
    types = {n.get("type") for n in nodes if isinstance(n, dict)}
    return _NODE_MANUAL in types and _NODE_END in types
