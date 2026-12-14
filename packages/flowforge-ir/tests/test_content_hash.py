"""Critical-path H1: canonical content hash is stable for identical IR."""

from __future__ import annotations

from flowforge_ir import compile_draft_to_ir, content_hash_for_ir


def _linear_draft(url: str = "https://example.test/ok") -> dict:
    return {
        "nodes": [
            {"id": "n1", "type": "Manual", "data": {"label": "Start"}},
            {"id": "n2", "type": "HTTP", "data": {"method": "GET", "url": url}},
            {"id": "n3", "type": "End"},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
        ],
    }


def test_content_hash_stable_for_identical_ir() -> None:
    ir_a = compile_draft_to_ir(_linear_draft())
    ir_b = compile_draft_to_ir(_linear_draft())
    assert content_hash_for_ir(ir_a) == content_hash_for_ir(ir_b)
    assert len(content_hash_for_ir(ir_a)) == 64


def test_content_hash_changes_when_ir_changes() -> None:
    ir_a = compile_draft_to_ir(_linear_draft(url="https://example.test/a"))
    ir_b = compile_draft_to_ir(_linear_draft(url="https://example.test/b"))
    assert content_hash_for_ir(ir_a) != content_hash_for_ir(ir_b)
