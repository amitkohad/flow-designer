"""Critical-path IR validation / compile tests (B2 T011)."""

from __future__ import annotations

import pytest

from flowforge_ir import (
    IR_SCHEMA_VERSION,
    IrValidationError,
    compile_draft_to_ir,
    validate_linear_graph,
)


def _manual_http_end() -> dict:
    return {
        "nodes": [
            {"id": "n1", "type": "Manual", "data": {"label": "Start"}},
            {
                "id": "n2",
                "type": "HTTP",
                "data": {"method": "GET", "url": "https://example.test/ok"},
            },
            {"id": "n3", "type": "End"},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
        ],
    }


def test_compile_manual_http_end_succeeds() -> None:
    ir = compile_draft_to_ir(_manual_http_end())
    assert ir["schema"] == IR_SCHEMA_VERSION
    assert ir["entry"] == "n1"
    assert [n["type"] for n in ir["nodes"]] == ["Manual", "HTTP", "End"]
    assert ir["nodes"][1]["config"]["method"] == "GET"
    assert validate_linear_graph(ir) == []


def test_compile_with_wait_node() -> None:
    draft = {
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
    ir = compile_draft_to_ir(draft)
    assert ir["nodes"][1]["config"]["duration_seconds"] == 0.01


def test_reject_missing_end() -> None:
    draft = {
        "nodes": [
            {"id": "n1", "type": "Manual"},
            {"id": "n2", "type": "HTTP", "data": {"method": "GET", "url": "https://x"}},
        ],
        "edges": [{"source": "n1", "target": "n2"}],
    }
    with pytest.raises(IrValidationError) as exc:
        compile_draft_to_ir(draft)
    assert any("exactly one End" in e for e in exc.value.errors)


def test_reject_branching_graph() -> None:
    draft = {
        "nodes": [
            {"id": "n1", "type": "Manual"},
            {"id": "n2", "type": "HTTP", "data": {"method": "GET", "url": "https://a"}},
            {"id": "n3", "type": "HTTP", "data": {"method": "GET", "url": "https://b"}},
            {"id": "n4", "type": "End"},
        ],
        "edges": [
            {"source": "n1", "target": "n2"},
            {"source": "n1", "target": "n3"},
            {"source": "n2", "target": "n4"},
        ],
    }
    errors = validate_linear_graph(
        {
            "nodes": [
                {"id": "n1", "type": "Manual", "config": {}},
                {"id": "n2", "type": "HTTP", "config": {"method": "GET", "url": "https://a"}},
                {"id": "n3", "type": "HTTP", "config": {"method": "GET", "url": "https://b"}},
                {"id": "n4", "type": "End", "config": {}},
            ],
            "edges": draft["edges"],
        }
    )
    assert errors
    assert any("exactly one outgoing" in e for e in errors)
