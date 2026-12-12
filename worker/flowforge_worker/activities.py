"""Connector/side-effect Activities. Workflow code stays deterministic."""

from __future__ import annotations

import asyncio

from temporalio import activity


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
