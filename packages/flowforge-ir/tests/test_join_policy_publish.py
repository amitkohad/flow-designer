"""Critical-path C5: JoinPolicy publish validation (N>M, zero inbound)."""

from __future__ import annotations

import pytest

from flowforge_ir import (
    IrValidationError,
    compile_draft_to_ir,
    serialize_canvas_draft,
)


def _split_merge_draft(
    *,
    inbound: int = 2,
    join_policy: dict | None = None,
    urls: bool = True,
) -> dict:
    """Manual → Split → N Wait branches → Merge → End."""
    policy = join_policy or {
        "mode": "wait_all",
        "n_of_m": None,
        "fail_fast": False,
        "ignore_failures": False,
        "per_branch_timeout_seconds": None,
        "overall_timeout_seconds": None,
    }
    nodes: list[dict] = [
        {"id": "n-manual", "type": "Manual", "data": {"label": "Start"}},
        {
            "id": "n-split",
            "type": "Split",
            "data": {"label": "Split", "paths": ["PATH A", "PATH B", "PATH C"]},
        },
        {
            "id": "n-merge",
            "type": "Merge",
            "data": {"label": "Merge", "join_policy": policy},
        },
        {"id": "n-end", "type": "End"},
    ]
    edges: list[dict] = [
        {"id": "e0", "source": "n-manual", "target": "n-split"},
        {"id": "e-merge-end", "source": "n-merge", "target": "n-end"},
    ]
    for index in range(inbound):
        nid = f"n-b{index}"
        nodes.append(
            {
                "id": nid,
                "type": "Wait",
                "data": {
                    "duration_seconds": 0.01,
                    **({"url": f"https://b{index}.example"} if urls else {}),
                },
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
    # Split validation requires >=2 outbound; pad with dummy Ends if inbound < 2.
    if inbound < 2:
        for index in range(inbound, 2):
            eid = f"n-orphan-{index}"
            nodes.append({"id": eid, "type": "End"})
            edges.append(
                {
                    "id": f"e-orphan-{index}",
                    "source": "n-split",
                    "target": eid,
                    "pathLabel": f"PATH {chr(ord('A') + index)}",
                }
            )
    return {"nodes": nodes, "edges": edges}


def test_publish_wait_all_fail_fast_with_timeouts() -> None:
    draft = _split_merge_draft(
        inbound=2,
        join_policy={
            "mode": "wait_all",
            "fail_fast": True,
            "ignore_failures": False,
            "per_branch_timeout_seconds": 600,
            "overall_timeout_seconds": 1800,
        },
    )
    ir = compile_draft_to_ir(draft)
    merge = next(n for n in ir["nodes"] if n["type"] == "Merge")
    policy = merge["config"]["join_policy"]
    assert policy["mode"] == "wait_all"
    assert policy["fail_fast"] is True
    assert policy["per_branch_timeout_seconds"] == 600.0
    assert policy["overall_timeout_seconds"] == 1800.0


def test_serialize_preserves_join_policy() -> None:
    draft = _split_merge_draft(
        join_policy={
            "mode": "n_of_m",
            "n_of_m": 2,
            "fail_fast": False,
            "ignore_failures": True,
            "per_branch_timeout_seconds": 60,
            "overall_timeout_seconds": 120,
        }
    )
    ir = serialize_canvas_draft(draft)
    merge = next(n for n in ir["nodes"] if n["type"] == "Merge")
    assert merge["config"]["join_policy"]["mode"] == "n_of_m"
    assert merge["config"]["join_policy"]["n_of_m"] == 2
    assert merge["config"]["join_policy"]["ignore_failures"] is True


def test_publish_rejects_zero_inbound_merge() -> None:
    draft = {
        "nodes": [
            {"id": "n-manual", "type": "Manual"},
            {
                "id": "n-split",
                "type": "Split",
                "data": {"paths": ["PATH A", "PATH B"]},
            },
            {"id": "n-a", "type": "Wait", "data": {"duration_seconds": 0.01}},
            {"id": "n-b", "type": "Wait", "data": {"duration_seconds": 0.01}},
            {
                "id": "n-merge",
                "type": "Merge",
                "data": {"join_policy": {"mode": "wait_all"}},
            },
            {"id": "n-end-a", "type": "End"},
            {"id": "n-end-b", "type": "End"},
            {"id": "n-end", "type": "End"},
        ],
        "edges": [
            {"source": "n-manual", "target": "n-split"},
            {"source": "n-split", "target": "n-a", "pathLabel": "PATH A"},
            {"source": "n-split", "target": "n-b", "pathLabel": "PATH B"},
            {"source": "n-a", "target": "n-end-a"},
            {"source": "n-b", "target": "n-end-b"},
            {"source": "n-merge", "target": "n-end"},
        ],
    }
    with pytest.raises(IrValidationError) as exc:
        compile_draft_to_ir(draft)
    assert any("zero inbound" in e for e in exc.value.errors)


def test_publish_rejects_n_greater_than_m() -> None:
    draft = _split_merge_draft(
        inbound=2,
        join_policy={"mode": "n_of_m", "n_of_m": 5},
    )
    with pytest.raises(IrValidationError) as exc:
        compile_draft_to_ir(draft)
    assert any("N=5" in e and "M=2" in e for e in exc.value.errors)
