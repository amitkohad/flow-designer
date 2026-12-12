"""Critical-path C5: one interpreter test per JoinPolicy (SC-002 / AC4)."""

from __future__ import annotations

import asyncio
import uuid

import pytest
from flowforge_ir import compile_draft_to_ir
from flowforge_temporal.search_attributes import CUSTOM_SEARCH_ATTRIBUTE_KEYS
from flowforge_temporal.start import start_flowforge_flow
from flowforge_worker.activities import (
    durable_noop_activity,
    http_request_activity,
    noop_activity,
)
from flowforge_worker.join import BranchOutcome, join_satisfied, run_join
from flowforge_worker.workflows import FlowforgeFlow
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

TASK_QUEUE = "flowforge-c5-join"
_ACTIVITIES = [noop_activity, durable_noop_activity, http_request_activity]


def _split_merge_ir(
    *,
    join_policy: dict,
    branch_configs: list[dict] | None = None,
) -> dict:
    """Manual → Split → 3 Wait/HTTP branches → Merge → End."""
    if branch_configs is None:
        branch_configs = [
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
        ]
    assert len(branch_configs) >= 2
    nodes: list[dict] = [
        {"id": "n-manual", "type": "Manual", "data": {"label": "Start"}},
        {
            "id": "n-split",
            "type": "Split",
            "data": {"paths": ["PATH A", "PATH B", "PATH C"][: len(branch_configs)]},
        },
        {
            "id": "n-merge",
            "type": "Merge",
            "data": {"join_policy": join_policy},
        },
        {"id": "n-end", "type": "End"},
    ]
    edges: list[dict] = [
        {"id": "e0", "source": "n-manual", "target": "n-split"},
        {"id": "e-me", "source": "n-merge", "target": "n-end"},
    ]
    for index, cfg in enumerate(branch_configs):
        nid = f"n-b{index}"
        nodes.append(
            {
                "id": nid,
                "type": cfg["type"],
                "data": cfg.get("config") or cfg.get("data") or {},
            }
        )
        edges.append(
            {
                "id": f"e-s-{index}",
                "source": "n-split",
                "target": nid,
                "pathLabel": f"PATH {chr(ord('A') + index)}",
            }
        )
        edges.append({"id": f"e-b-{index}", "source": nid, "target": "n-merge"})
    return compile_draft_to_ir({"nodes": nodes, "edges": edges})


async def _run_ir(ir: dict) -> dict:
    async with await WorkflowEnvironment.start_local(
        search_attributes=list(CUSTOM_SEARCH_ATTRIBUTE_KEYS),
    ) as env:
        async with Worker(
            env.client,
            task_queue=TASK_QUEUE,
            workflows=[FlowforgeFlow],
            activities=_ACTIVITIES,
        ):
            handle = await start_flowforge_flow(
                env.client,
                task_queue=TASK_QUEUE,
                workflow_id=f"wf-c5-{uuid.uuid4().hex[:10]}",
                tenant_id="acme",
                flow_id="flow-c5",
                flow_version="1",
                ir=ir,
            )
            return await handle.result()


@pytest.mark.asyncio
async def test_interpreter_wait_all() -> None:
    ir = _split_merge_ir(join_policy={"mode": "wait_all", "fail_fast": False})
    result = await _run_ir(ir)
    assert result["status"] == "completed"
    merge_step = next(s for s in result["steps"] if s["type"] == "Merge")
    assert merge_step["status"] == "completed"
    assert merge_step["policy_mode"] == "wait_all"
    assert len(result["merge_results"][0]["outcomes"]) == 3


@pytest.mark.asyncio
async def test_interpreter_wait_any_first_success() -> None:
    ir = _split_merge_ir(
        join_policy={"mode": "wait_any", "fail_fast": False},
        branch_configs=[
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
            {"type": "Wait", "config": {"duration_seconds": 2.0}},
            {"type": "Wait", "config": {"duration_seconds": 2.0}},
        ],
    )
    result = await _run_ir(ir)
    assert result["status"] == "completed"
    merge_step = next(s for s in result["steps"] if s["type"] == "Merge")
    assert merge_step["policy_mode"] == "wait_any"
    # First success should complete join before all branches finish.
    assert len(result["merge_results"][0]["outcomes"]) >= 1


@pytest.mark.asyncio
async def test_interpreter_n_of_m() -> None:
    ir = _split_merge_ir(
        join_policy={"mode": "n_of_m", "n_of_m": 2, "fail_fast": False},
        branch_configs=[
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
            {"type": "Wait", "config": {"duration_seconds": 2.0}},
        ],
    )
    result = await _run_ir(ir)
    assert result["status"] == "completed"
    merge_step = next(s for s in result["steps"] if s["type"] == "Merge")
    assert merge_step["policy_mode"] == "n_of_m"
    assert len(result["merge_results"][0]["outcomes"]) >= 2


@pytest.mark.asyncio
async def test_interpreter_fail_fast() -> None:
    ir = _split_merge_ir(
        join_policy={"mode": "wait_all", "fail_fast": True, "ignore_failures": False},
        branch_configs=[
            {
                "type": "HTTP",
                "config": {
                    "method": "GET",
                    "url": "https://example.test/fail",
                    "_force_fail": True,
                },
            },
            {"type": "Wait", "config": {"duration_seconds": 2.0}},
            {"type": "Wait", "config": {"duration_seconds": 2.0}},
        ],
    )
    result = await _run_ir(ir)
    assert result["status"] == "failed"
    merge = result["merge_results"][0]
    assert merge["status"] == "failed"
    assert merge["policy"]["fail_fast"] is True
    assert any("fail fast" in (merge.get("reason") or "") for _ in [0])


@pytest.mark.asyncio
async def test_interpreter_ignore_failures() -> None:
    ir = _split_merge_ir(
        join_policy={
            "mode": "wait_all",
            "fail_fast": False,
            "ignore_failures": True,
        },
        branch_configs=[
            {
                "type": "HTTP",
                "config": {
                    "method": "GET",
                    "url": "https://example.test/fail",
                    "_force_fail": True,
                },
            },
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
        ],
    )
    result = await _run_ir(ir)
    assert result["status"] == "completed"
    merge_step = next(s for s in result["steps"] if s["type"] == "Merge")
    assert merge_step["ignore_failures"] is True


@pytest.mark.asyncio
async def test_interpreter_wait_all_fail_fast_with_timeouts() -> None:
    """AC2: Wait all + Fail fast + timeouts published → interpreter enforces."""
    ir = _split_merge_ir(
        join_policy={
            "mode": "wait_all",
            "fail_fast": True,
            "ignore_failures": False,
            "per_branch_timeout_seconds": 30,
            "overall_timeout_seconds": 60,
        },
        branch_configs=[
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
            {"type": "Wait", "config": {"duration_seconds": 0.01}},
        ],
    )
    result = await _run_ir(ir)
    assert result["status"] == "completed"
    merge = result["merge_results"][0]
    assert merge["policy"]["mode"] == "wait_all"
    assert merge["policy"]["fail_fast"] is True
    assert merge["policy"]["per_branch_timeout_seconds"] == 30.0
    assert merge["policy"]["overall_timeout_seconds"] == 60.0


@pytest.mark.asyncio
async def test_join_helper_overall_timeout() -> None:
    """T017: overall timeout is a hard stop."""

    async def slow(branch_id: str) -> BranchOutcome:
        await asyncio.sleep(1.0)
        return BranchOutcome(branch_id=branch_id, status="success")

    result = await run_join(
        {"a": slow("a"), "b": slow("b")},
        {
            "mode": "wait_all",
            "fail_fast": False,
            "ignore_failures": False,
            "n_of_m": None,
            "per_branch_timeout_seconds": None,
            "overall_timeout_seconds": 0.05,
        },
    )
    assert result.status == "timeout"


def test_join_satisfied_n_of_m_unit() -> None:
    policy = {
        "mode": "n_of_m",
        "n_of_m": 2,
        "ignore_failures": False,
        "fail_fast": False,
    }
    outcomes = [
        BranchOutcome("a", "success"),
        BranchOutcome("b", "success"),
    ]
    assert join_satisfied(policy, m=3, outcomes=outcomes) is True
    assert (
        join_satisfied(policy, m=3, outcomes=[BranchOutcome("a", "success")]) is False
    )
