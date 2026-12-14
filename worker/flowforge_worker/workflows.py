"""Interpreter Workflow — linear + Split/Merge + HumanApproval Updates (B2/C5/D1)."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.exceptions import ApplicationError

with workflow.unsafe.imports_passed_through():
    from flowforge_worker.activities import (
        complete_human_task_activity,
        create_human_task_activity,
        durable_noop_activity,
        http_request_activity,
        noop_activity,
        notify_activity,
    )
    from flowforge_worker.join import (
        BranchOutcome,
        JoinResult,
        parse_join_policy,
        run_join,
    )
    from flowforge_worker.retry_presets import retry_policy_for_preset

FLOWFORGE_FLOW_NAME = "FlowforgeFlow"
# Keep in sync with flowforge_ir.human_approval.APPROVAL_UPDATE_NAME
APPROVAL_UPDATE_NAME = "submit_approval"
_VALID_DECISIONS = frozenset({"approve", "reject"})

_NODE_MANUAL = "Manual"
_NODE_HTTP = "HTTP"
_NODE_NOTIFY = "Notify"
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
    C5: Split fan-out + Merge JoinPolicy.
    D1: HumanApproval awaits Temporal Update; inbox projection via Activities.
    """

    def __init__(self) -> None:
        self._awaiting_node_id: str | None = None
        self._awaiting_task_id: str | None = None
        self._pending_decision: dict[str, Any] | None = None
        self._last_accepted: dict[str, Any] | None = None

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

    @workflow.update(name=APPROVAL_UPDATE_NAME)
    def submit_approval(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Accept a human decision while a HumanApproval node is awaiting."""
        decision = _normalize_decision_payload(payload)
        update_info = workflow.current_update_info()
        accepted = {
            **decision,
            "node_id": self._awaiting_node_id,
            "task_id": self._awaiting_task_id,
            "update_id": update_info.id if update_info else None,
            "accepted_at": workflow.now().isoformat(),
        }
        self._pending_decision = accepted
        self._last_accepted = accepted
        return {
            "status": "accepted",
            "decision": accepted["decision"],
            "actor_id": accepted["actor_id"],
            "node_id": accepted["node_id"],
            "task_id": accepted["task_id"],
            "update_id": accepted["update_id"],
        }

    @submit_approval.validator
    def validate_submit_approval(self, payload: dict[str, Any]) -> None:
        """
        Reject Updates that are not currently awaitable.

        Duplicate Submit after accept → ApplicationError (safe rejection).
        """
        if self._awaiting_node_id is None or self._awaiting_task_id is None:
            raise ApplicationError(
                "No HumanApproval is awaiting a decision",
                type="ApprovalNotPending",
                non_retryable=True,
            )
        if self._pending_decision is not None:
            raise ApplicationError(
                "Approval already submitted for this HumanApproval node",
                type="ApprovalAlreadySubmitted",
                non_retryable=True,
            )
        _normalize_decision_payload(payload)

    async def _run_graph(self, ir: dict[str, Any]) -> dict[str, Any]:
        nodes = {
            str(n["id"]): n
            for n in ir.get("nodes", [])
            if isinstance(n, dict) and n.get("id") is not None
        }
        outgoing: dict[str, list[str]] = {nid: [] for nid in nodes}
        incoming: dict[str, list[str]] = {nid: [] for nid in nodes}
        # source -> [(target, path_label)] for HumanApproval approve/reject routing.
        labeled_out: dict[str, list[tuple[str, Any]]] = {nid: [] for nid in nodes}
        for edge in ir.get("edges", []) or []:
            if not isinstance(edge, dict):
                continue
            source = edge.get("source")
            target = edge.get("target")
            if isinstance(source, str) and isinstance(target, str):
                if source in outgoing and target in nodes:
                    outgoing[source].append(target)
                    incoming[target].append(source)
                    labeled_out[source].append(
                        (target, edge.get("path_label", edge.get("pathLabel")))
                    )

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
        notify_results: list[dict[str, Any]] = []
        merge_results: list[dict[str, Any]] = []
        approval_results: list[dict[str, Any]] = []
        tenant_id = str(ir.get("tenant_id") or "")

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
                step, http_result, failed = await self._exec_http(
                    current, config, tenant_id=tenant_id
                )
                steps.append(step)
                http_results.append(http_result)
                if failed:
                    return {
                        "status": "failed",
                        "node_count": len(nodes),
                        "steps": steps,
                        "http_results": http_results,
                        "notify_results": notify_results,
                        "merge_results": merge_results,
                        "failed_node": current,
                    }
                current = _single_out(outgoing, current)
                continue

            if ntype == _NODE_NOTIFY:
                step, notify_result, failed = await self._exec_notify(
                    current, config, tenant_id=tenant_id
                )
                steps.append(step)
                notify_results.append(notify_result)
                if failed:
                    return {
                        "status": "failed",
                        "node_count": len(nodes),
                        "steps": steps,
                        "http_results": http_results,
                        "notify_results": notify_results,
                        "merge_results": merge_results,
                        "approval_results": approval_results,
                        "failed_node": current,
                    }
                current = _single_out(outgoing, current)
                continue

            if ntype == _NODE_HUMAN:
                step, approval = await self._exec_human_approval(
                    current, config, run_context=_run_context(ir)
                )
                steps.append(step)
                approval_results.append(approval)
                decision = str(approval.get("decision") or "")
                nxt = _next_after_approval(labeled_out.get(current) or [], decision)
                if nxt is None:
                    return {
                        "status": "failed",
                        "node_count": len(nodes),
                        "steps": steps,
                        "http_results": http_results,
                        "merge_results": merge_results,
                        "approval_results": approval_results,
                        "failed_node": current,
                        "error": (
                            f"HumanApproval '{current}' has no outbound for "
                            f"decision '{decision}'"
                        ),
                    }
                current = nxt
                continue

            if ntype == _NODE_END:
                steps.append({"id": current, "type": ntype, "status": "completed"})
                await workflow.wait_condition(workflow.all_handlers_finished)
                return {
                    "status": "completed",
                    "node_count": len(nodes),
                    "steps": steps,
                    "http_results": http_results,
                    "notify_results": notify_results,
                    "merge_results": merge_results,
                    "approval_results": approval_results,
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
                        "notify_results": notify_results,
                        "merge_results": merge_results,
                        "approval_results": approval_results,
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
                    approval_results=approval_results,
                    run_context=_run_context(ir),
                    notify_results=notify_results,
                    tenant_id=tenant_id,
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
                        "notify_results": notify_results,
                        "merge_results": merge_results,
                        "approval_results": approval_results,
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
            "notify_results": notify_results,
            "merge_results": merge_results,
            "approval_results": approval_results,
            "error": "IR ended without End node",
        }

    async def _exec_human_approval(
        self,
        node_id: str,
        config: dict[str, Any],
        *,
        run_context: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        assignees = config.get("assignees") or []
        if not isinstance(assignees, list):
            assignees = []
        label = config.get("label")
        info = workflow.info()

        created = await workflow.execute_activity(
            create_human_task_activity,
            {
                "tenant_id": run_context.get("tenant_id") or "",
                "workflow_id": info.workflow_id,
                "run_id": info.run_id,
                "flow_id": run_context.get("flow_id") or "",
                "flow_version": run_context.get("flow_version") or "",
                "node_id": node_id,
                "label": label,
                "assignees": [str(a) for a in assignees],
            },
            start_to_close_timeout=timedelta(seconds=60),
        )
        task_id = str(created["id"])

        self._awaiting_node_id = node_id
        self._awaiting_task_id = task_id
        self._pending_decision = None

        await workflow.wait_condition(lambda: self._pending_decision is not None)
        decision = dict(self._pending_decision or {})

        completed = await workflow.execute_activity(
            complete_human_task_activity,
            {
                "task_id": task_id,
                "actor_id": decision.get("actor_id"),
                "decision": decision.get("decision"),
                "note": decision.get("note"),
                "update_id": decision.get("update_id"),
            },
            start_to_close_timeout=timedelta(seconds=60),
        )

        self._awaiting_node_id = None
        self._awaiting_task_id = None
        self._pending_decision = None

        approval = {
            "node_id": node_id,
            "task_id": task_id,
            "decision": decision.get("decision"),
            "actor_id": decision.get("actor_id"),
            "note": decision.get("note"),
            "update_id": decision.get("update_id"),
            "accepted_at": decision.get("accepted_at"),
            "completed_at": (completed.get("decision") or {}).get("decided_at"),
            "projection": completed,
        }
        step = {
            "id": node_id,
            "type": _NODE_HUMAN,
            "status": "completed",
            "decision": decision.get("decision"),
            "actor_id": decision.get("actor_id"),
            "task_id": task_id,
        }
        return step, approval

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
        approval_results: list[dict[str, Any]],
        run_context: dict[str, Any],
        notify_results: list[dict[str, Any]],
        tenant_id: str,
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
                    step, http_result, failed = await self._exec_http(
                        current, config, tenant_id=tenant_id
                    )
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
                elif ntype == _NODE_NOTIFY:
                    step, notify_result, failed = await self._exec_notify(
                        current, config, tenant_id=tenant_id
                    )
                    branch_steps.append(step)
                    notify_results.append(notify_result)
                    if failed:
                        steps.extend(branch_steps)
                        return BranchOutcome(
                            branch_id=root,
                            status="failed",
                            error=f"Notify failed on '{current}'",
                            steps=tuple(branch_steps),
                        )
                elif ntype == _NODE_HUMAN:
                    step, approval = await self._exec_human_approval(
                        current, config, run_context=run_context
                    )
                    branch_steps.append(step)
                    approval_results.append(approval)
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
        self,
        node_id: str,
        config: dict[str, Any],
        *,
        tenant_id: str,
    ) -> tuple[dict[str, Any], dict[str, Any], bool]:
        params: dict[str, Any] = {
            "method": config.get("method") or "GET",
            "url": config.get("url") or "",
            # Secret values never enter Workflow args — only refs / flags.
            "use_connector_secret": bool(config.get("use_connector_secret")),
            "tenant_id": tenant_id,
        }
        headers = config.get("headers")
        if isinstance(headers, dict):
            # Non-secret static headers only (designer must not embed credentials).
            params["headers"] = headers
        if "body" in config:
            params["body"] = config["body"]
        retry_preset = str(config.get("retry_preset") or "default")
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
                heartbeat_timeout=timedelta(seconds=30),
                retry_policy=retry_policy_for_preset(retry_preset),
            )
        failed = not bool(http_result.get("ok"))
        step = {
            "id": node_id,
            "type": _NODE_HTTP,
            "status": "failed" if failed else "completed",
            "retry_preset": retry_preset,
            "http": {
                "status_code": http_result.get("status_code"),
                "ok": http_result.get("ok"),
                "secret_header_applied": http_result.get("secret_header_applied"),
            },
        }
        return step, http_result, failed

    async def _exec_notify(
        self,
        node_id: str,
        config: dict[str, Any],
        *,
        tenant_id: str,
    ) -> tuple[dict[str, Any], dict[str, Any], bool]:
        params: dict[str, Any] = {
            "channel": config.get("channel") or "slack",
            "message": config.get("message") or "",
            "to": config.get("to") or config.get("recipient") or "",
            "subject": config.get("subject") or "Flowforge notification",
            "use_connector_secret": bool(
                config.get("use_connector_secret", True)
            ),
            "tenant_id": tenant_id,
        }
        # Non-secret test/webhook override only (never API tokens).
        if config.get("webhook_url"):
            params["webhook_url"] = config["webhook_url"]
        if config.get("smtp_host"):
            params["smtp_host"] = config["smtp_host"]
        if config.get("smtp_port") is not None:
            params["smtp_port"] = config["smtp_port"]
        if config.get("from"):
            params["from"] = config["from"]

        retry_preset = str(config.get("retry_preset") or "default")
        try:
            notify_result = await workflow.execute_activity(
                notify_activity,
                params,
                start_to_close_timeout=timedelta(seconds=60),
                heartbeat_timeout=timedelta(seconds=30),
                retry_policy=retry_policy_for_preset(retry_preset),
            )
            failed = not bool(notify_result.get("ok"))
        except Exception as exc:  # Activity exhausted retries
            notify_result = {
                "ok": False,
                "channel": params["channel"],
                "error": str(exc),
            }
            failed = True

        step = {
            "id": node_id,
            "type": _NODE_NOTIFY,
            "status": "failed" if failed else "completed",
            "retry_preset": retry_preset,
            "notify": {
                "ok": notify_result.get("ok"),
                "channel": notify_result.get("channel"),
            },
        }
        return step, notify_result, failed


def _normalize_decision_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApplicationError(
            "Approval payload must be an object",
            type="InvalidApprovalPayload",
            non_retryable=True,
        )
    decision = str(
        payload.get("decision") or payload.get("outcome") or ""
    ).strip().lower()
    if decision not in _VALID_DECISIONS:
        raise ApplicationError(
            f"decision must be one of {sorted(_VALID_DECISIONS)}",
            type="InvalidApprovalDecision",
            non_retryable=True,
        )
    actor_id = payload.get("actor_id", payload.get("actorId", payload.get("actor")))
    if not isinstance(actor_id, str) or not actor_id.strip():
        raise ApplicationError(
            "actor_id is required",
            type="InvalidApprovalActor",
            non_retryable=True,
        )
    note = payload.get("note")
    return {
        "decision": decision,
        "actor_id": actor_id.strip(),
        "note": str(note) if note is not None else None,
    }


def _run_context(ir: dict[str, Any]) -> dict[str, str]:
    """
    Resolve tenant/flow pin for inbox projection.

    Prefer IR `_run_context` (tests / start helper), then Workflow memo.
    """
    raw = ir.get("_run_context")
    ctx: dict[str, str] = {}
    if isinstance(raw, dict):
        for key in ("tenant_id", "flow_id", "flow_version"):
            value = raw.get(key)
            if value is not None:
                ctx[key] = str(value)

    try:
        memo = workflow.memo() or {}
    except Exception:  # pragma: no cover - sandbox edge
        memo = {}
    if isinstance(memo, dict):
        for key in ("tenant_id", "flow_id", "flow_version"):
            if key not in ctx and memo.get(key) is not None:
                ctx[key] = str(memo[key])
    return ctx


def _single_out(outgoing: dict[str, list[str]], node_id: str) -> str | None:
    outs = outgoing.get(node_id) or []
    return outs[0] if outs else None


def _next_after_approval(
    outbound: list[tuple[str, Any]], decision: str
) -> str | None:
    """Route approve/reject per labeled outs; single out is used for both."""
    if not outbound:
        return None
    if len(outbound) == 1:
        return outbound[0][0]
    wanted = str(decision).strip().lower()
    for target, label in outbound:
        key = _decision_label(label)
        if key == wanted:
            return target
    return None


def _decision_label(raw: Any) -> str | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    key = raw.strip().lower().replace(" ", "").replace("-", "_")
    if key in {"approve", "approved", "approval", "path_approve", "yes"}:
        return "approve"
    if key in {"reject", "rejected", "rejection", "path_reject", "no", "deny"}:
        return "reject"
    return None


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
