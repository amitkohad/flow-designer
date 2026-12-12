"""Compile designer draft graphs into immutable linear IR."""

from __future__ import annotations

from typing import Any

from flowforge_ir.schema import (
    IR_SCHEMA_VERSION,
    NODE_TYPE_ALIASES,
    NODE_TYPE_END,
    NODE_TYPE_HTTP,
    NODE_TYPE_MANUAL,
    NODE_TYPE_WAIT,
)
from flowforge_ir.validate import IrValidationError, assert_valid_linear_graph


def compile_draft_to_ir(draft: dict[str, Any]) -> dict[str, Any]:
    """
    Normalize a draft graph into published IR and validate linearity.

    Raises IrValidationError with actionable messages on failure.
    """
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
        node_type = _normalize_type(node.get("type"), node_id)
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
        edges.append({"id": edge_id, "source": source, "target": target})

    manuals = [n for n in nodes if n["type"] == NODE_TYPE_MANUAL]
    entry = manuals[0]["id"] if len(manuals) == 1 else None
    ir: dict[str, Any] = {
        "schema": IR_SCHEMA_VERSION,
        "entry": entry,
        "nodes": nodes,
        "edges": edges,
    }
    assert_valid_linear_graph(ir)
    return ir


def _normalize_type(raw: Any, node_id: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise IrValidationError([f"node '{node_id}' requires a type"])
    key = raw.strip()
    alias = NODE_TYPE_ALIASES.get(key.lower().replace(" ", "").replace("-", "_"))
    if alias:
        return alias
    # Preserve canonical casing when already correct.
    for canonical in (
        NODE_TYPE_MANUAL,
        NODE_TYPE_HTTP,
        NODE_TYPE_WAIT,
        NODE_TYPE_END,
    ):
        if key.lower() == canonical.lower():
            return canonical
    raise IrValidationError(
        [f"node '{node_id}' has unsupported type {raw!r} for linear IR"]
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
        }
        headers = raw.get("headers")
        if isinstance(headers, dict):
            config["headers"] = {
                str(k): str(v) for k, v in headers.items() if v is not None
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

    return {}
