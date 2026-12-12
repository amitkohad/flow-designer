"""Critical-path Split / BranchEdge IR serialization (C3 / T005+T008)."""

from __future__ import annotations

import pytest

from flowforge_ir import (
    DEFAULT_SPLIT_PATH_LABELS,
    IrValidationError,
    compile_draft_to_ir,
    serialize_canvas_draft,
)


def _split_draft() -> dict:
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
                "type": "HTTP",
                "data": {"method": "GET", "url": "https://a.example/check"},
            },
            {
                "id": "n-b",
                "type": "HTTP",
                "data": {"method": "GET", "url": "https://b.example/check"},
            },
            {
                "id": "n-c",
                "type": "HTTP",
                "data": {"method": "GET", "url": "https://c.example/check"},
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
            {"id": "e-ra", "source": "n-a", "target": "n-end"},
            {"id": "e-rb", "source": "n-b", "target": "n-end"},
            {"id": "e-rc", "source": "n-c", "target": "n-end"},
        ],
    }


def test_serialize_split_preserves_path_abc_branch_edges() -> None:
    ir = serialize_canvas_draft(_split_draft())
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


def test_linear_compile_rejects_split_with_actionable_error() -> None:
    with pytest.raises(IrValidationError) as exc:
        compile_draft_to_ir(_split_draft())
    assert any("Split/Merge" in e and "C5" in e for e in exc.value.errors)
