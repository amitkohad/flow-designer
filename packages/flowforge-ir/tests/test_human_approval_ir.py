"""Critical-path D1: HumanApproval IR + assignee rules (T001)."""

from __future__ import annotations

import pytest

from flowforge_ir import (
    APPROVAL_UPDATE_NAME,
    IrValidationError,
    compile_draft_to_ir,
    validate_canvas_graph,
)


def _manual_approval_end(*, assignees: object = ("finance@acme.test",)) -> dict:
    return {
        "nodes": [
            {"id": "n1", "type": "Manual", "data": {"label": "Start"}},
            {
                "id": "n2",
                "type": "HumanApproval",
                "data": {
                    "label": "Approve vendor",
                    "assignees": list(assignees)
                    if isinstance(assignees, (list, tuple))
                    else assignees,
                },
            },
            {"id": "n3", "type": "End"},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
        ],
    }


def test_compile_human_approval_with_assignees() -> None:
    ir = compile_draft_to_ir(_manual_approval_end())
    node = next(n for n in ir["nodes"] if n["type"] == "HumanApproval")
    assert node["config"]["label"] == "Approve vendor"
    assert node["config"]["assignees"] == ["finance@acme.test"]
    assert node["config"]["update_name"] == APPROVAL_UPDATE_NAME
    assert validate_canvas_graph(ir) == []


def test_assignee_aliases_and_dedupe() -> None:
    draft = {
        "nodes": [
            {"id": "n1", "type": "Manual"},
            {
                "id": "n2",
                "type": "HumanApproval",
                "data": {
                    "label": "Approve",
                    "assigned_to": [{"id": "a"}, {"user_id": "c"}, "b", "a"],
                },
            },
            {"id": "n3", "type": "End"},
        ],
        "edges": [
            {"source": "n1", "target": "n2"},
            {"source": "n2", "target": "n3"},
        ],
    }
    ir = compile_draft_to_ir(draft)
    node = next(n for n in ir["nodes"] if n["type"] == "HumanApproval")
    assert node["config"]["assignees"] == ["a", "c", "b"]


def test_reject_missing_assignees() -> None:
    draft = _manual_approval_end(assignees=[])
    with pytest.raises(IrValidationError) as exc:
        compile_draft_to_ir(draft)
    assert any("at least one assignee" in e for e in exc.value.errors)


def test_compile_approve_reject_dual_outs() -> None:
    draft = {
        "nodes": [
            {"id": "n1", "type": "Manual"},
            {
                "id": "n2",
                "type": "HumanApproval",
                "data": {"label": "Approve vendor", "assignees": ["ops@acme.test"]},
            },
            {"id": "n3", "type": "End"},
            {"id": "n4", "type": "End"},
        ],
        "edges": [
            {"source": "n1", "target": "n2"},
            {"source": "n2", "target": "n3", "path_label": "approve"},
            {"source": "n2", "target": "n4", "path_label": "reject"},
        ],
    }
    ir = compile_draft_to_ir(draft)
    assert validate_canvas_graph(ir) == []
    labels = {
        (e["target"], e.get("path_label"))
        for e in ir["edges"]
        if e["source"] == "n2"
    }
    assert labels == {("n3", "approve"), ("n4", "reject")}


def test_reject_dual_outs_without_labels() -> None:
    draft = {
        "nodes": [
            {"id": "n1", "type": "Manual"},
            {
                "id": "n2",
                "type": "HumanApproval",
                "data": {"assignees": ["ops@acme.test"]},
            },
            {"id": "n3", "type": "End"},
            {"id": "n4", "type": "End"},
        ],
        "edges": [
            {"source": "n1", "target": "n2"},
            {"source": "n2", "target": "n3"},
            {"source": "n2", "target": "n4"},
        ],
    }
    with pytest.raises(IrValidationError) as exc:
        compile_draft_to_ir(draft)
    assert any("approve and reject" in e for e in exc.value.errors)
