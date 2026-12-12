"""Interpreter Workflow — linear + Split/Merge join policies (B2 / C5)."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from flowforge_worker.activities import (
        durable_noop_activity,
        http_request_activity,
        noop_activity,
    )
    from flowforge_worker.join import (
        BranchOutcome,
        JoinResult,
        parse_join_policy,
        run_join,
    )

FLOWFORGE_FLOW_NAME = "FlowforgeFlow"

_NODE_MANUAL = "Manual"
_NODE_HTTP = "HTTP"
_NODE_WAIT = "Wait"
_NODE_END = "End"
_NODE_SPLIT = "Split"
_NODE_MERGE = "Merge"
_NODE_HUMAN = "HumanApproval"


@workflow.defn(name=FLOWFORGE_FLOW_NAME)
class FlowforgeFlow:
    """
    Generic interpreter Workflow (constitution II).

    B2: linear Manual → HTTP/Wait → End.
    C5: Split fan-out + Merge JoinPolicy (Wait all / any / N of M,
    Fail fast, Ignore failures, per-branch + overall timeouts).
    """

    @workflow.run
    async def run(self, ir: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = ir or {}
        hold = float(payload.get("_test_hold_seconds") or 0)
        if hold > 0:
            result = await workflow.execute_activity(
                durable_noop_activity,
                hold,
                start_to_close_timeout=timedelta(seconds=120),
                heartbeat_timeout=timedelta(seconds=30),
            )
            return {
                "status": "completed",
                "activity_result": result,
                "node_count": _node_count(payload),
                "steps": [],
            }

        if _is_interpreter_ir(payload):
            return await self._run_graph(payload)

        result = await workflow.execute_activity(
            noop_activity,
            start_to_close_timeout=timedelta(seconds=60),
        )
        return {
            "status": "completed",
            "activity_result": result,
            "node_count": _node_count(payload),
            "steps": [],
        }

    async def _run_graph(self, ir: dict[str, Any]) -> dict[str, Any]:
        nodes = {
            str(n["id"]): n
            for n in ir.get("nodes", [])
            if isinstance(n, dict) and n.get("id") is not None
        }
        outgoing: dict[str, list[str]] = {nid: [] for nid in nodes}
        incoming: dict[str, list[str]] = {nid: [] for nid in nodes}
        for edge in ir.get("edges", []) or []:
            if not isinstance(edge, dict):
                continue
            source = edge.get("source")
            target = edge.get("target")
            if isinstance(source, str) and isinstance(target, str):
                if source in outgoing and target in nodes:
                    outgoing[source].append(target)
                    incoming[target].append(source)

        current = ir.get("entry")
        if not isinstance(current, str) or current not in nodes:
            current = next(
                (nid for nid, n in nodes.items() if n.get("type") == _NODE_MANUAL),
                None,
            )
        if current is None:
            raise ValueError("IR missing Manual entry")

        steps: list[dict[str, Any]] = []
        http_results: list[dict[str, Any]] = []
        merge_results: list[dict[str, Any]] = []

        while current is not None:
            node = nodes[current]
            ntype = str(node.get("type") or "")
            config = node.get("config") if isinstance(node.get("config"), dict) else {}

            if ntype == _NODE_MANUAL:
                steps.append({"id": current, "type": ntype, "status": "started"})
                current = _single_out(outgoing, current)
                continue

            if ntype == _NODE_WAIT:
                step = await self._exec_wait(current, config)
                steps.append(step)
                current = _single_out(outgoing, current)
                continue

            if ntype == _NODE_HTTP:
                step, http_result, failed = await self._exec_http(current, config)
                steps.append(step)
                http_results.append(http_result)
                if failed:
                    return {
                        "status": "failed",
                        "node_count": len(nodes),
                        "steps": steps,
                        "http_results": http_results,
                        "merge_results": merge_results,
                        "failed_node": current,
                    }
                current = _single_out(outgoing, current)
                continue

            if ntype == _NODE_HUMAN:
                # Epic D owns Update await; C5 treats as pass-through after Merge.
                steps.append({"id": current, "type": ntype, "status": "skipped"})
                current = _single_out(outgoing, current)
                continue

            if ntype == _NODE_END:
                steps.append({"id": current, "type": ntype, "status": "completed"})
                return {
                    "status": "completed",
                    "node_count": len(nodes),
                    "steps": steps,
                    "http_results": http_results,
                    "merge_results": merge_results,
                }

            if ntype == _NODE_SPLIT:
                steps.append({"id": current, "type": ntype, "status": "started"})
                branch_roots = list(outgoing.get(current) or [])
                merge_id = _find_merge_for_split(nodes, outgoing, branch_roots)
                if merge_id is None:
                    return {
                        "status": "failed",
                        "node_count": len(nodes),
                        "steps": steps,
                        "http_results": http_results,
                        "merge_results": merge_results,
                        "error": f"Split '{current}' has no reachable Merge",
                    }
                merge_node = nodes[merge_id]
                merge_cfg = (
                    merge_node.get("config")
                    if isinstance(merge_node.get("config"), dict)
                    else {}
                )
                policy = parse_join_policy(merge_cfg.get("join_policy"))
                join_result = await self._run_split_branches(
                    branch_roots=branch_roots,
                    merge_id=merge_id,
                    nodes=nodes,
                    outgoing=outgoing,
                    policy=policy,
                    steps=steps,
                    http_results=http_results,
                )
                merge_results.append(
                    {
                        "merge_id": merge_id,
                        "split_id": current,
                        "policy": policy,
                        "status": join_result.status,
                        "reason": join_result.reason,
                        "outcomes": [
                            {
                                "branch_id": o.branch_id,
                                "status": o.status,
                                "error": o.error,
                            }
                            for o in join_result.outcomes
                        ],
                    }
                )
                steps.append(
                    {
                        "id": merge_id,
                        "type": _NODE_MERGE,
                        "status": join_result.status,
                        "policy_mode": policy.get("mode"),
                        "fail_fast": bool(policy.get("fail_fast")),
                        "ignore_failures": bool(policy.get("ignore_failures")),
                        "reason": join_result.reason,
                    }
                )
                if join_result.status != "completed":
                    return {
                        "status": "failed",
                        "node_count": len(nodes),
                        "steps": steps,
                        "http_results": http_results,
                        "merge_results": merge_results,
                        "failed_node": merge_id,
                        "error": join_result.reason,
                    }
                current = _single_out(outgoing, merge_id)
                continue

            if ntype == _NODE_MERGE:
                # Reached only if Merge is entered outside Split handling.
                steps.append(
                    {
                        "id": current,
                        "type": ntype,
                        "status": "completed",
                        "note": "merge entered on linear path",
                    }
                )
                current = _single_out(outgoing, current)
                continue

            raise ValueError(f"unsupported node type in IR: {ntype}")

        return {
            "status": "failed",
            "node_count": len(nodes),
            "steps": steps,
            "http_results": http_results,
            "merge_results": merge_results,
            "error": "IR ended without End node",
        }

    async def _run_split_branches(
        self,
        *,
        branch_roots: list[str],
        merge_id: str,
        nodes: dict[str, dict[str, Any]],
        outgoing: dict[str, list[str]],
        policy: dict[str, object],
        steps: list[dict[str, Any]],
        http_results: list[dict[str, Any]],
    ) -> JoinResult:
        async def _branch(root: str) -> BranchOutcome:
            branch_steps: list[dict[str, Any]] = []
            current: str | None = root
            while current is not None and current != merge_id:
                node = nodes[current]
                ntype = str(node.get("type") or "")
                config = (
                    node.get("config") if isinstance(node.get("config"), dict) else {}
                )
                if ntype == _NODE_WAIT:
                    step = await self._exec_wait(current, config)
                    branch_steps.append(step)
                elif ntype == _NODE_HTTP:
                    step, http_result, failed = await self._exec_http(current, config)
                    branch_steps.append(step)
                    http_results.append(http_result)
                    if failed:
                        steps.extend(branch_steps)
                        return BranchOutcome(
                            branch_id=root,
                            status="failed",
                            error=f"HTTP failed on '{current}'",
                            steps=tuple(branch_steps),
                        )
                elif ntype == _NODE_HUMAN:
                    branch_steps.append(
                        {"id": current, "type": ntype, "status": "skipped"}
                    )
                elif ntype == _NODE_END:
                    # Orphan End on an unmerged branch — treat as branch end.
                    branch_steps.append(
                        {"id": current, "type": ntype, "status": "completed"}
                    )
                    steps.extend(branch_steps)
                    return BranchOutcome(
                        branch_id=root,
                        status="success",
                        steps=tuple(branch_steps),
                    )
                elif ntype in {_NODE_SPLIT, _NODE_MERGE, _NODE_MANUAL}:
                    steps.extend(branch_steps)
                    return BranchOutcome(
                        branch_id=root,
                        status="failed",
                        error=f"unexpected {ntype} inside branch '{root}'",
                        steps=tuple(branch_steps),
                    )
                else:
                    steps.extend(branch_steps)
                    return BranchOutcome(
                        branch_id=root,
                        status="failed",
                        error=f"unsupported branch node type {ntype}",
                        steps=tuple(branch_steps),
                    )

                outs = outgoing.get(current) or []
                if not outs:
                    steps.extend(branch_steps)
                    return BranchOutcome(
                        branch_id=root,
                        status="failed",
                        error=f"branch '{root}' dead-ends at '{current}'",
                        steps=tuple(branch_steps),
                    )
                # Prefer edge into Merge when present.
                if merge_id in outs:
                    current = merge_id
                else:
                    current = outs[0]

            steps.extend(branch_steps)
            return BranchOutcome(
                branch_id=root,
                status="success",
                steps=tuple(branch_steps),
            )

        runners = {root: _branch(root) for root in branch_roots}
        return await run_join(runners, policy)

    async def _exec_wait(
        self, node_id: str, config: dict[str, Any]
    ) -> dict[str, Any]:
        seconds = float(config.get("duration_seconds") or 0)
        if seconds > 0:
            await workflow.sleep(seconds)
        return {
            "id": node_id,
            "type": _NODE_WAIT,
            "status": "completed",
            "duration_seconds": seconds,
        }

    async def _exec_http(
        self, node_id: str, config: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, Any], bool]:
        params = {
            "method": config.get("method") or "GET",
            "url": config.get("url") or "",
        }
        headers = config.get("headers")
        if isinstance(headers, dict):
            params["headers"] = headers
        if "body" in config:
            params["body"] = config["body"]
        # Deterministic test hook: fail without outbound I/O.
        if config.get("_force_fail") is True:
            http_result = {
                "ok": False,
                "status_code": 500,
                "url": params["url"],
                "method": params["method"],
                "body": "",
                "error": "forced failure",
            }
        else:
            http_result = await workflow.execute_activity(
                http_request_activity,
                params,
                start_to_close_timeout=timedelta(seconds=60),
            )
        failed = not bool(http_result.get("ok"))
        step = {
            "id": node_id,
            "type": _NODE_HTTP,
            "status": "failed" if failed else "completed",
            "http": {
                "status_code": http_result.get("status_code"),
                "ok": http_result.get("ok"),
            },
        }
        return step, http_result, failed


def _single_out(outgoing: dict[str, list[str]], node_id: str) -> str | None:
    outs = outgoing.get(node_id) or []
    return outs[0] if outs else None


def _find_merge_for_split(
    nodes: dict[str, dict[str, Any]],
    outgoing: dict[str, list[str]],
    branch_roots: list[str],
) -> str | None:
    """Find the Merge that all (or any) branch paths converge into."""
    merges: list[str] = []
    for root in branch_roots:
        found = _walk_to_merge(nodes, outgoing, root)
        if found is not None:
            merges.append(found)
    if not merges:
        return None
    # Prefer the most common Merge id among branches.
    return max(set(merges), key=merges.count)


def _walk_to_merge(
    nodes: dict[str, dict[str, Any]],
    outgoing: dict[str, list[str]],
    start: str,
) -> str | None:
    current: str | None = start
    seen: set[str] = set()
    while current is not None and current not in seen:
        seen.add(current)
        ntype = str(nodes[current].get("type") or "")
        if ntype == _NODE_MERGE:
            return current
        outs = outgoing.get(current) or []
        if not outs:
            return None
        # Follow first out; if any out is Merge, prefer it.
        merge_outs = [t for t in outs if str(nodes[t].get("type") or "") == _NODE_MERGE]
        current = merge_outs[0] if merge_outs else outs[0]
    return None


def _node_count(payload: dict[str, Any]) -> int:
    nodes = payload.get("nodes")
    return len(nodes) if isinstance(nodes, list) else 0


def _is_interpreter_ir(payload: dict[str, Any]) -> bool:
    schema = payload.get("schema")
    nodes = payload.get("nodes")
    if schema == "flowforge.ir.v0" and isinstance(nodes, list) and nodes:
        return True
    if not isinstance(nodes, list) or not nodes:
        return False
    types = {n.get("type") for n in nodes if isinstance(n, dict)}
    return _NODE_MANUAL in types and _NODE_END in types


# Keep asyncio imported for Temporal workflow sandbox determinism checks.
_ = asyncio
