"""Critical-path Split / BranchEdge IR serialization (C3 / T005+T008)."""

from __future__ import annotations

from flowforge_ir import (
    DEFAULT_SPLIT_PATH_LABELS,
    compile_draft_to_ir,
    serialize_canvas_draft,
)


def _split_merge_draft() -> dict:
    return {
        "nodes": [
            {"id": "n-manual", "type": "Manual", "data": {"label": "Start"}},
            {
                "id": "n-split",
                "type": "Split",
                "data": {"label": "Split", "paths": list(DEFAULT_SPLIT_PATH_LABELS)},
            },
            {
                "id": "n-a",
                "type": "Wait",
                "data": {"duration_seconds": 0.01},
            },
            {
                "id": "n-b",
                "type": "Wait",
                "data": {"duration_seconds": 0.01},
            },
            {
                "id": "n-c",
                "type": "Wait",
                "data": {"duration_seconds": 0.01},
            },
            {
                "id": "n-merge",
                "type": "Merge",
                "data": {
                    "join_policy": {
                        "mode": "wait_all",
                        "fail_fast": False,
                        "ignore_failures": False,
                    }
                },
            },
            {"id": "n-end", "type": "End"},
        ],
        "edges": [
            {"id": "e0", "source": "n-manual", "target": "n-split"},
            {
                "id": "e-a",
                "source": "n-split",
                "target": "n-a",
                "pathLabel": "PATH A",
            },
            {
                "id": "e-b",
                "source": "n-split",
                "target": "n-b",
                "path_label": "PATH B",
            },
            {
                "id": "e-c",
                "source": "n-split",
                "target": "n-c",
                "data": {"pathLabel": "PATH C"},
            },
            {"id": "e-ra", "source": "n-a", "target": "n-merge"},
            {"id": "e-rb", "source": "n-b", "target": "n-merge"},
            {"id": "e-rc", "source": "n-c", "target": "n-merge"},
            {"id": "e-me", "source": "n-merge", "target": "n-end"},
        ],
    }


def test_serialize_split_preserves_path_abc_branch_edges() -> None:
    ir = serialize_canvas_draft(_split_merge_draft())
    split = next(n for n in ir["nodes"] if n["type"] == "Split")
    assert split["config"]["paths"] == list(DEFAULT_SPLIT_PATH_LABELS)

    path_edges = [
        e for e in ir["edges"] if e["source"] == split["id"] and "path_label" in e
    ]
    assert sorted(e["path_label"] for e in path_edges) == [
        "PATH A",
        "PATH B",
        "PATH C",
    ]


def test_compile_split_merge_publishes_with_join_policy() -> None:
    ir = compile_draft_to_ir(_split_merge_draft())
    merge = next(n for n in ir["nodes"] if n["type"] == "Merge")
    assert merge["config"]["join_policy"]["mode"] == "wait_all"
    assert ir["entry"] == "n-manual"
