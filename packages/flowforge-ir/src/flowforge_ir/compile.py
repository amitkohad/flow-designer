"""Compile designer draft graphs into immutable IR (linear publish + canvas)."""

from __future__ import annotations

from typing import Any

from flowforge_ir.human_approval import normalize_human_approval_config
from flowforge_ir.join_policy import normalize_join_policy
from flowforge_ir.schema import (
    CANVAS_NODE_TYPES,
    DEFAULT_SPLIT_PATH_LABELS,
    IR_SCHEMA_VERSION,
    LINEAR_NODE_TYPES,
    NODE_TYPE_ALIASES,
    NODE_TYPE_END,
    NODE_TYPE_HTTP,
    NODE_TYPE_HUMAN_APPROVAL,
    NODE_TYPE_MANUAL,
    NODE_TYPE_MERGE,
    NODE_TYPE_NOTIFY,
    NODE_TYPE_SPLIT,
    NODE_TYPE_WAIT,
)
from flowforge_ir.validate import (
    IrValidationError,
    assert_valid_canvas_graph,
    assert_valid_linear_graph,
)


def serialize_canvas_draft(draft: dict[str, Any]) -> dict[str, Any]:
    """
    Normalize a designer draft including Split/Merge BranchEdges.

    Does not enforce linear publish rules — use compile_draft_to_ir for that.
    """
    nodes, edges, entry = _normalize_draft(draft, allow_canvas=True)
    return {
        "schema": IR_SCHEMA_VERSION,
        "entry": entry,
        "nodes": nodes,
        "edges": edges,
    }


def compile_draft_to_ir(draft: dict[str, Any]) -> dict[str, Any]:
    """
    Normalize a draft graph into published IR and validate.

    Linear graphs use linear rules; Split/Merge graphs use canvas + JoinPolicy
    validation (zero inbound / N>M blocked with actionable errors).
    """
    nodes, edges, entry = _normalize_draft(draft, allow_canvas=True)
    ir: dict[str, Any] = {
        "schema": IR_SCHEMA_VERSION,
        "entry": entry,
        "nodes": nodes,
        "edges": edges,
    }
    # Canvas rules for Split/Merge/HumanApproval; pure linear stays on B2 rules.
    needs_canvas = any(n["type"] not in LINEAR_NODE_TYPES for n in nodes)
    if needs_canvas:
        assert_valid_canvas_graph(ir)
    else:
        assert_valid_linear_graph(ir)
    return ir


def _normalize_draft(
    draft: dict[str, Any], *, allow_canvas: bool
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
    if not isinstance(draft, dict):
        raise IrValidationError(["draft graph must be an object"])

    raw_nodes = draft.get("nodes")
    raw_edges = draft.get("edges")
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
        raise IrValidationError(["draft graph requires nodes and edges arrays"])

    nodes: list[dict[str, Any]] = []
    for index, node in enumerate(raw_nodes):
        if not isinstance(node, dict):
            raise IrValidationError([f"nodes[{index}] must be an object"])
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id.strip():
            raise IrValidationError([f"nodes[{index}] requires a non-empty string id"])
        node_type = _normalize_type(node.get("type"), node_id, allow_canvas=allow_canvas)
        config = _normalize_config(node, node_type)
        nodes.append({"id": node_id, "type": node_type, "config": config})

    edges: list[dict[str, Any]] = []
    for index, edge in enumerate(raw_edges):
        if not isinstance(edge, dict):
            raise IrValidationError([f"edges[{index}] must be an object"])
        source = edge.get("source")
        target = edge.get("target")
        if not isinstance(source, str) or not isinstance(target, str):
            raise IrValidationError(
                [f"edges[{index}] requires string source and target"]
            )
        edge_id = edge.get("id")
        if not isinstance(edge_id, str) or not edge_id.strip():
            edge_id = f"e-{source}-{target}"
        serialized: dict[str, Any] = {
            "id": edge_id,
            "source": source,
            "target": target,
        }
        path_label = _edge_path_label(edge)
        if path_label is not None:
            serialized["path_label"] = path_label
        edges.append(serialized)

    manuals = [n for n in nodes if n["type"] == NODE_TYPE_MANUAL]
    entry = manuals[0]["id"] if len(manuals) == 1 else None
    return nodes, edges, entry


def _edge_path_label(edge: dict[str, Any]) -> str | None:
    raw = edge.get("path_label", edge.get("pathLabel"))
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    data = edge.get("data")
    if isinstance(data, dict):
        nested = data.get("path_label", data.get("pathLabel"))
        if isinstance(nested, str) and nested.strip():
            return nested.strip()
    return None


def _normalize_type(raw: Any, node_id: str, *, allow_canvas: bool) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise IrValidationError([f"node '{node_id}' requires a type"])
    key = raw.strip()
    alias = NODE_TYPE_ALIASES.get(key.lower().replace(" ", "").replace("-", "_"))
    if alias:
        if not allow_canvas and alias not in {
            NODE_TYPE_MANUAL,
            NODE_TYPE_HTTP,
            NODE_TYPE_NOTIFY,
            NODE_TYPE_WAIT,
            NODE_TYPE_END,
        }:
            raise IrValidationError(
                [f"node '{node_id}' has unsupported type {raw!r} for linear IR"]
            )
        return alias
    allowed = CANVAS_NODE_TYPES if allow_canvas else {
        NODE_TYPE_MANUAL,
        NODE_TYPE_HTTP,
        NODE_TYPE_NOTIFY,
        NODE_TYPE_WAIT,
        NODE_TYPE_END,
    }
    for canonical in sorted(allowed):
        if key.lower() == canonical.lower():
            return canonical
    raise IrValidationError(
        [
            f"node '{node_id}' has unsupported type {raw!r} for "
            f"{'canvas' if allow_canvas else 'linear'} IR"
        ]
    )


def _normalize_config(node: dict[str, Any], node_type: str) -> dict[str, Any]:
    raw = node.get("config")
    if not isinstance(raw, dict):
        raw = node.get("data")
    if not isinstance(raw, dict):
        raw = {}

    if node_type == NODE_TYPE_HTTP:
        method = raw.get("method", "GET")
        url = raw.get("url", "")
        config: dict[str, Any] = {
            "method": str(method).upper() if method is not None else "GET",
            "url": str(url) if url is not None else "",
            "retry_preset": str(raw.get("retry_preset") or "default"),
            "use_connector_secret": bool(raw.get("use_connector_secret", False)),
        }
        headers = raw.get("headers")
        if isinstance(headers, dict):
            # Static non-secret headers only — credentials live in the secret store.
            config["headers"] = {
                str(k): str(v) for k, v in headers.items() if v is not None
            }
        return config

    if node_type == NODE_TYPE_NOTIFY:
        channel = str(raw.get("channel") or "slack").strip().lower()
        if channel not in {"slack", "email"}:
            channel = "slack"
        config = {
            "channel": channel,
            "message": str(raw.get("message") or ""),
            "to": str(raw.get("to") or raw.get("recipient") or ""),
            "subject": str(raw.get("subject") or "Flowforge notification"),
            "retry_preset": str(raw.get("retry_preset") or "default"),
            "use_connector_secret": bool(raw.get("use_connector_secret", True)),
        }
        return config

    if node_type == NODE_TYPE_WAIT:
        duration = raw.get("duration_seconds", raw.get("seconds", raw.get("delay")))
        try:
            duration_seconds = float(duration)
        except (TypeError, ValueError):
            duration_seconds = 0.0
        return {"duration_seconds": duration_seconds}

    if node_type == NODE_TYPE_MANUAL:
        label = raw.get("label")
        return {"label": str(label)} if label is not None else {}

    if node_type == NODE_TYPE_SPLIT:
        paths = raw.get("paths")
        if isinstance(paths, list) and all(isinstance(p, str) for p in paths):
            return {"paths": [str(p) for p in paths]}
        return {"paths": list(DEFAULT_SPLIT_PATH_LABELS)}

    if node_type == NODE_TYPE_MERGE:
        join = raw.get("join_policy", raw.get("joinPolicy"))
        return {"join_policy": normalize_join_policy(join)}

    if node_type == NODE_TYPE_HUMAN_APPROVAL:
        return normalize_human_approval_config(raw)

    return {}
