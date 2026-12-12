"""Interpreter Workflow stubs (Temporal Python SDK)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from flowforge_worker.activities import durable_noop_activity, noop_activity

FLOWFORGE_FLOW_NAME = "FlowforgeFlow"


@workflow.defn(name=FLOWFORGE_FLOW_NAME)
class FlowforgeFlow:
    """
    Generic interpreter Workflow (constitution II).

    A4 stub: run a noop Activity once. Full IR walk lands in later stories.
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
        else:
            result = await workflow.execute_activity(
                noop_activity,
                start_to_close_timeout=timedelta(seconds=60),
            )
        nodes = payload.get("nodes") if isinstance(payload.get("nodes"), list) else []
        return {
            "status": "completed",
            "activity_result": result,
            "node_count": len(nodes),
        }
