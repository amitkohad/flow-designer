"""Validate linear Manual → … → End graphs before publish."""

from __future__ import annotations

from typing import Any

from flowforge_ir.schema import (
    LINEAR_NODE_TYPES,
    NODE_TYPE_END,
    NODE_TYPE_HTTP,
    NODE_TYPE_MANUAL,
    NODE_TYPE_WAIT,
)


class IrValidationError(ValueError):
    """Raised when a graph fails linear IR validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = list(errors)
        message = "; ".join(self.errors) if self.errors else "invalid IR"
        super().__init__(message)


def validate_linear_graph(graph: dict[str, Any]) -> list[str]:
    """
    Return actionable validation errors for a linear B2 graph.

    Empty list means the graph is valid for publish.
    """
    errors: list[str] = []
    if not isinstance(graph, dict):
        return ["graph must be an object"]

    raw_nodes = graph.get("nodes")
    raw_edges = graph.get("edges")
    if not isinstance(raw_nodes, list):
        errors.append("nodes must be an array")
        return errors
    if not isinstance(raw_edges, list):
        errors.append("edges must be an array")
        return errors
    if not raw_nodes:
        errors.append("graph must contain at least Manual and End nodes")
        return errors

    nodes: dict[str, dict[str, Any]] = {}
    for index, node in enumerate(raw_nodes):
        if not isinstance(node, dict):
            errors.append(f"nodes[{index}] must be an object")
            continue
        node_id = node.get("id")
        if not isinstance(node_id, str) or not node_id.strip():
            errors.append(f"nodes[{index}] requires a non-empty string id")
            continue
        if node_id in nodes:
            errors.append(f"duplicate node id '{node_id}'")
            continue
        node_type = node.get("type")
        if not isinstance(node_type, str) or node_type not in LINEAR_NODE_TYPES:
            errors.append(
                f"node '{node_id}' type must be one of "
                f"{sorted(LINEAR_NODE_TYPES)} (got {node_type!r})"
            )
            continue
        nodes[node_id] = node

    if errors:
        return errors

    manuals = [n for n in nodes.values() if n["type"] == NODE_TYPE_MANUAL]
    ends = [n for n in nodes.values() if n["type"] == NODE_TYPE_END]
    if len(manuals) != 1:
        errors.append(f"graph must have exactly one Manual start (found {len(manuals)})")
    if len(ends) != 1:
        errors.append(f"graph must have exactly one End node (found {len(ends)})")

    outgoing: dict[str, list[str]] = {nid: [] for nid in nodes}
    incoming: dict[str, list[str]] = {nid: [] for nid in nodes}
    for index, edge in enumerate(raw_edges):
        if not isinstance(edge, dict):
            errors.append(f"edges[{index}] must be an object")
            continue
        source = edge.get("source")
        target = edge.get("target")
        if not isinstance(source, str) or source not in nodes:
            errors.append(f"edges[{index}] source '{source}' is unknown")
            continue
        if not isinstance(target, str) or target not in nodes:
            errors.append(f"edges[{index}] target '{target}' is unknown")
            continue
        if source == target:
            errors.append(f"edges[{index}] must not be a self-loop on '{source}'")
            continue
        outgoing[source].append(target)
        incoming[target].append(source)

    if errors:
        return errors

    for node_id, node in nodes.items():
        outs = outgoing[node_id]
        ins = incoming[node_id]
        ntype = node["type"]
        if ntype == NODE_TYPE_END:
            if outs:
                errors.append(f"End node '{node_id}' must have no outgoing edges")
            if len(ins) != 1:
                errors.append(
                    f"End node '{node_id}' must have exactly one incoming edge "
                    f"(found {len(ins)})"
                )
        elif ntype == NODE_TYPE_MANUAL:
            if ins:
                errors.append(f"Manual node '{node_id}' must have no incoming edges")
            if len(outs) != 1:
                errors.append(
                    f"Manual node '{node_id}' must have exactly one outgoing edge "
                    f"(found {len(outs)})"
                )
        else:
            if len(ins) != 1:
                errors.append(
                    f"node '{node_id}' must have exactly one incoming edge "
                    f"(found {len(ins)})"
                )
            if len(outs) != 1:
                errors.append(
                    f"node '{node_id}' must have exactly one outgoing edge "
                    f"(found {len(outs)})"
                )

    for node_id, node in nodes.items():
        cfg = _node_config(node)
        ntype = node["type"]
        if ntype == NODE_TYPE_HTTP:
            method = cfg.get("method")
            url = cfg.get("url")
            if not isinstance(method, str) or not method.strip():
                errors.append(f"HTTP node '{node_id}' requires config.method")
            if not isinstance(url, str) or not url.strip():
                errors.append(f"HTTP node '{node_id}' requires config.url")
        elif ntype == NODE_TYPE_WAIT:
            duration = cfg.get("duration_seconds")
            if not isinstance(duration, (int, float)) or duration <= 0:
                errors.append(
                    f"Wait node '{node_id}' requires config.duration_seconds > 0"
                )

    if errors or not manuals:
        return errors

    # Single path from Manual must visit every node and end at End.
    start_id = manuals[0]["id"]
    visited: list[str] = []
    current: str | None = start_id
    seen: set[str] = set()
    while current is not None:
        if current in seen:
            errors.append("graph contains a cycle; linear IR requires a single path")
            break
        seen.add(current)
        visited.append(current)
        outs = outgoing[current]
        current = outs[0] if outs else None

    if not errors:
        if set(visited) != set(nodes):
            missing = sorted(set(nodes) - set(visited))
            errors.append(
                "linear path from Manual does not reach all nodes "
                f"(unreachable: {missing})"
            )
        end_id = ends[0]["id"] if ends else None
        if visited and visited[-1] != end_id:
            errors.append("linear path must terminate at the End node")

    return errors


def assert_valid_linear_graph(graph: dict[str, Any]) -> None:
    """Raise IrValidationError when the graph is invalid."""
    errors = validate_linear_graph(graph)
    if errors:
        raise IrValidationError(errors)


def _node_config(node: dict[str, Any]) -> dict[str, Any]:
    for key in ("config", "data"):
        value = node.get(key)
        if isinstance(value, dict):
            return value
    return {}
