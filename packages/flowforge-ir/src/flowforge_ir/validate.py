"""Validate linear and Split/Merge canvas graphs before publish."""

from __future__ import annotations

from typing import Any

from flowforge_ir.human_approval import (
    validate_human_approval_config,
    validate_human_approval_edges,
)
from flowforge_ir.join_policy import JOIN_MODES, normalize_join_policy
from flowforge_ir.schema import (
    CANVAS_NODE_TYPES,
    JOIN_POLICY_N_OF_M,
    LINEAR_NODE_TYPES,
    NODE_TYPE_END,
    NODE_TYPE_HTTP,
    NODE_TYPE_HUMAN_APPROVAL,
    NODE_TYPE_MANUAL,
    NODE_TYPE_MERGE,
    NODE_TYPE_SPLIT,
    NODE_TYPE_WAIT,
)


class IrValidationError(ValueError):
    """Raised when a graph fails IR validation."""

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


def validate_canvas_graph(graph: dict[str, Any]) -> list[str]:
    """
    Validate a Split/Merge (or mixed) canvas graph for publish.

    Enforces JoinPolicy rules: zero inbound Merge blocked; N-of-M with N > M
    blocked; actionable messages for builders.
    """
    errors: list[str] = []
    if not isinstance(graph, dict):
        return ["graph must be an object"]

    raw_nodes = graph.get("nodes")
    raw_edges = graph.get("edges")
    if not isinstance(raw_nodes, list):
        return ["nodes must be an array"]
    if not isinstance(raw_edges, list):
        return ["edges must be an array"]
    if not raw_nodes:
        return ["graph must contain at least Manual and End nodes"]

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
        if not isinstance(node_type, str) or node_type not in CANVAS_NODE_TYPES:
            errors.append(
                f"node '{node_id}' type must be one of "
                f"{sorted(CANVAS_NODE_TYPES)} (got {node_type!r})"
            )
            continue
        nodes[node_id] = node

    if errors:
        return errors

    manuals = [n for n in nodes.values() if n["type"] == NODE_TYPE_MANUAL]
    ends = [n for n in nodes.values() if n["type"] == NODE_TYPE_END]
    if len(manuals) != 1:
        errors.append(f"graph must have exactly one Manual start (found {len(manuals)})")
    if len(ends) < 1:
        errors.append("graph must have at least one End node")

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
        cfg = _node_config(node)

        if ntype == NODE_TYPE_MANUAL:
            if ins:
                errors.append(f"Manual node '{node_id}' must have no incoming edges")
            if len(outs) != 1:
                errors.append(
                    f"Manual node '{node_id}' must have exactly one outgoing edge "
                    f"(found {len(outs)})"
                )
        elif ntype == NODE_TYPE_END:
            if outs:
                errors.append(f"End node '{node_id}' must have no outgoing edges")
        elif ntype == NODE_TYPE_SPLIT:
            if len(ins) != 1:
                errors.append(
                    f"Split node '{node_id}' must have exactly one incoming edge "
                    f"(found {len(ins)})"
                )
            if len(outs) < 2:
                errors.append(
                    f"Split node '{node_id}' must fan out to at least 2 branches "
                    f"(found {len(outs)})"
                )
        elif ntype == NODE_TYPE_MERGE:
            m = len(ins)
            if m == 0:
                errors.append(
                    f"Merge node '{node_id}' has zero inbound branches; "
                    "route at least one branch before publish"
                )
            if len(outs) != 1:
                errors.append(
                    f"Merge node '{node_id}' must have exactly one outgoing edge "
                    f"(found {len(outs)})"
                )
            errors.extend(_validate_merge_join_policy(node_id, cfg, inbound_count=m))
        elif ntype == NODE_TYPE_HTTP:
            if len(ins) < 1:
                errors.append(f"HTTP node '{node_id}' requires an incoming edge")
            if len(outs) != 1:
                errors.append(
                    f"HTTP node '{node_id}' must have exactly one outgoing edge "
                    f"(found {len(outs)})"
                )
            method = cfg.get("method")
            url = cfg.get("url")
            if not isinstance(method, str) or not method.strip():
                errors.append(f"HTTP node '{node_id}' requires config.method")
            if not isinstance(url, str) or not url.strip():
                errors.append(f"HTTP node '{node_id}' requires config.url")
        elif ntype == NODE_TYPE_WAIT:
            if len(ins) < 1:
                errors.append(f"Wait node '{node_id}' requires an incoming edge")
            if len(outs) != 1:
                errors.append(
                    f"Wait node '{node_id}' must have exactly one outgoing edge "
                    f"(found {len(outs)})"
                )
            duration = cfg.get("duration_seconds")
            if not isinstance(duration, (int, float)) or duration <= 0:
                errors.append(
                    f"Wait node '{node_id}' requires config.duration_seconds > 0"
                )
        elif ntype == NODE_TYPE_HUMAN_APPROVAL:
            if len(ins) < 1:
                errors.append(
                    f"HumanApproval node '{node_id}' requires an incoming edge"
                )
            outbound: list[tuple[str, Any]] = []
            for edge in raw_edges:
                if not isinstance(edge, dict):
                    continue
                if edge.get("source") != node_id:
                    continue
                target = edge.get("target")
                if not isinstance(target, str):
                    continue
                label = edge.get("path_label", edge.get("pathLabel"))
                outbound.append((target, label))
            errors.extend(
                validate_human_approval_edges(node_id, outbound=outbound)
            )
            errors.extend(validate_human_approval_config(node_id, cfg))
        else:
            # Other canvas types: single in / single out.
            if len(ins) < 1:
                errors.append(f"node '{node_id}' requires an incoming edge")
            if len(outs) != 1:
                errors.append(
                    f"node '{node_id}' must have exactly one outgoing edge "
                    f"(found {len(outs)})"
                )

    return errors


def assert_valid_canvas_graph(graph: dict[str, Any]) -> None:
    """Raise IrValidationError when a canvas graph is invalid."""
    errors = validate_canvas_graph(graph)
    if errors:
        raise IrValidationError(errors)


def _validate_merge_join_policy(
    node_id: str, cfg: dict[str, Any], *, inbound_count: int
) -> list[str]:
    errors: list[str] = []
    raw_join = cfg.get("join_policy", cfg.get("joinPolicy"))
    policy = normalize_join_policy(raw_join if isinstance(raw_join, dict) else {})
    mode = policy["mode"]
    if mode not in JOIN_MODES:
        errors.append(
            f"Merge node '{node_id}' join_policy.mode must be one of "
            f"{sorted(JOIN_MODES)} (got {mode!r})"
        )
        return errors

    if mode == JOIN_POLICY_N_OF_M:
        n = policy["n_of_m"]
        if not isinstance(n, int) or n < 1:
            errors.append(
                f"Merge node '{node_id}' N-of-M policy requires n_of_m >= 1 "
                f"(got {n!r})"
            )
        elif inbound_count > 0 and n > inbound_count:
            errors.append(
                f"Merge node '{node_id}' N-of-M policy has N={n} greater than "
                f"M={inbound_count} inbound branches; lower N or route more branches"
            )
    return errors


def _node_config(node: dict[str, Any]) -> dict[str, Any]:
    for key in ("config", "data"):
        value = node.get(key)
        if isinstance(value, dict):
            return value
    return {}
