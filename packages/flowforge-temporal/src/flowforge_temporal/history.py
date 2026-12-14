"""Run history → step timeline + event-history slice (F2 / 005 US2).

Describe remains authoritative for status. History powers the debugger timeline.
Never put secrets/PII into Search Attributes; history payloads are redacted lightly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from google.protobuf.json_format import MessageToDict
from temporalio.api.enums.v1 import EventType
from temporalio.api.history.v1 import HistoryEvent
from temporalio.client import Client, WorkflowHistory


def _ts(event: HistoryEvent) -> datetime | None:
    if not event.HasField("event_time"):
        return None
    seconds = event.event_time.seconds
    nanos = event.event_time.nanos
    return datetime.fromtimestamp(seconds + nanos / 1e9, tz=timezone.utc)


def _event_type_name(event: HistoryEvent) -> str:
    try:
        return EventType.Name(event.event_type)
    except ValueError:
        return str(event.event_type)


@dataclass
class TimelineStep:
    """One debugger timeline row (IR node and/or Activity)."""

    id: str
    kind: str
    title: str
    status: str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    parallel_group: str | None = None
    activity_name: str | None = None
    activity_id: str | None = None
    error: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)
    event_ids: list[int] = field(default_factory=list)


@dataclass
class HistoryEventSlice:
    event_id: int
    event_type: str
    event_time: datetime | None
    summary: dict[str, Any]


@dataclass
class RunTimeline:
    steps: list[TimelineStep]
    history_events: list[HistoryEventSlice]
    source: str
    parallel_groups: list[str]


def _payload_preview(payloads: Any, *, limit: int = 240) -> str | None:
    """Best-effort decode of failure/result payloads without dumping secrets."""
    if payloads is None:
        return None
    try:
        data = MessageToDict(payloads) if hasattr(payloads, "DESCRIPTOR") else payloads
        text = str(data)
    except Exception:  # noqa: BLE001 — defensive for proto variants
        text = str(payloads)
    if len(text) > limit:
        return text[: limit - 1] + "…"
    return text


def history_event_slice(events: list[HistoryEvent], *, limit: int = 80) -> list[HistoryEventSlice]:
    """Compact event-history slice for the debugger (T004)."""
    interesting = {
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_STARTED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_FAILED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_CANCELED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_TERMINATED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_TIMED_OUT,
        EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED,
        EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED,
        EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED,
        EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED,
        EventType.EVENT_TYPE_ACTIVITY_TASK_TIMED_OUT,
        EventType.EVENT_TYPE_ACTIVITY_TASK_CANCELED,
        EventType.EVENT_TYPE_TIMER_STARTED,
        EventType.EVENT_TYPE_TIMER_FIRED,
        EventType.EVENT_TYPE_WORKFLOW_EXECUTION_CANCEL_REQUESTED,
    }
    out: list[HistoryEventSlice] = []
    for event in events:
        if event.event_type not in interesting:
            continue
        summary: dict[str, Any] = {}
        et = event.event_type
        if et == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED:
            attrs = event.activity_task_scheduled_event_attributes
            summary = {
                "activity_id": attrs.activity_id,
                "activity_type": attrs.activity_type.name if attrs.activity_type else None,
            }
        elif et == EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED:
            attrs = event.activity_task_failed_event_attributes
            failure = attrs.failure
            summary = {
                "message": failure.message if failure else None,
                "scheduled_event_id": attrs.scheduled_event_id,
            }
        elif et == EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED:
            attrs = event.activity_task_completed_event_attributes
            summary = {"scheduled_event_id": attrs.scheduled_event_id}
        elif et == EventType.EVENT_TYPE_WORKFLOW_EXECUTION_FAILED:
            attrs = event.workflow_execution_failed_event_attributes
            failure = attrs.failure
            summary = {"message": failure.message if failure else None}
        elif et == EventType.EVENT_TYPE_WORKFLOW_EXECUTION_TERMINATED:
            attrs = event.workflow_execution_terminated_event_attributes
            summary = {"reason": attrs.reason}
        out.append(
            HistoryEventSlice(
                event_id=int(event.event_id),
                event_type=_event_type_name(event),
                event_time=_ts(event),
                summary=summary,
            )
        )
        if len(out) >= limit:
            break
    return out


def timeline_from_activity_history(events: list[HistoryEvent]) -> list[TimelineStep]:
    """Build Activity-centric timeline rows from history (supports parallel groups)."""
    pending: dict[int, TimelineStep] = {}
    steps: list[TimelineStep] = []

    for event in events:
        et = event.event_type
        if et == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED:
            attrs = event.activity_task_scheduled_event_attributes
            name = attrs.activity_type.name if attrs.activity_type else "activity"
            step = TimelineStep(
                id=f"activity:{attrs.activity_id or event.event_id}",
                kind="Activity",
                title=name,
                status="scheduled",
                started_at=_ts(event),
                activity_name=name,
                activity_id=attrs.activity_id or None,
                event_ids=[int(event.event_id)],
            )
            pending[int(event.event_id)] = step
            steps.append(step)
        elif et == EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED:
            attrs = event.activity_task_started_event_attributes
            step = pending.get(int(attrs.scheduled_event_id))
            if step is not None:
                step.status = "running"
                step.event_ids.append(int(event.event_id))
                if step.started_at is None:
                    step.started_at = _ts(event)
        elif et == EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED:
            attrs = event.activity_task_completed_event_attributes
            step = pending.get(int(attrs.scheduled_event_id))
            if step is not None:
                step.status = "completed"
                step.completed_at = _ts(event)
                step.event_ids.append(int(event.event_id))
        elif et == EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED:
            attrs = event.activity_task_failed_event_attributes
            step = pending.get(int(attrs.scheduled_event_id))
            if step is not None:
                step.status = "failed"
                step.completed_at = _ts(event)
                step.event_ids.append(int(event.event_id))
                failure = attrs.failure
                step.error = (
                    failure.message
                    if failure and failure.message
                    else _payload_preview(failure)
                    or "Activity failed"
                )
        elif et == EventType.EVENT_TYPE_ACTIVITY_TASK_TIMED_OUT:
            attrs = event.activity_task_timed_out_event_attributes
            step = pending.get(int(attrs.scheduled_event_id))
            if step is not None:
                step.status = "timed_out"
                step.completed_at = _ts(event)
                step.event_ids.append(int(event.event_id))
                step.error = "Activity timed out"
        elif et == EventType.EVENT_TYPE_ACTIVITY_TASK_CANCELED:
            attrs = event.activity_task_canceled_event_attributes
            step = pending.get(int(attrs.scheduled_event_id))
            if step is not None:
                step.status = "canceled"
                step.completed_at = _ts(event)
                step.event_ids.append(int(event.event_id))

    _assign_parallel_groups(steps)
    return steps


def _assign_parallel_groups(steps: list[TimelineStep]) -> None:
    """Mark overlapping Activity intervals as the same parallel group."""
    activities = [s for s in steps if s.kind == "Activity" and s.started_at is not None]
    group_id = 0
    used: set[int] = set()
    for i, a in enumerate(activities):
        if i in used:
            continue
        end_a = a.completed_at or datetime.now(tz=timezone.utc)
        peers = [i]
        for j, b in enumerate(activities):
            if j == i or j in used or b.started_at is None:
                continue
            end_b = b.completed_at or datetime.now(tz=timezone.utc)
            # Overlap if intervals intersect.
            if a.started_at <= end_b and b.started_at <= end_a:
                peers.append(j)
        if len(peers) > 1:
            group_id += 1
            label = f"parallel-{group_id}"
            for idx in peers:
                activities[idx].parallel_group = label
                used.add(idx)


def timeline_from_ir_steps(raw_steps: list[dict[str, Any]]) -> list[TimelineStep]:
    """Map interpreter result `steps` (includes Split/Merge) into timeline rows."""
    out: list[TimelineStep] = []
    parallel_open = False
    group_label = "parallel-1"
    for raw in raw_steps:
        if not isinstance(raw, dict):
            continue
        node_id = str(raw.get("id") or "")
        ntype = str(raw.get("type") or "Step")
        status = str(raw.get("status") or "unknown")
        error = None
        if isinstance(raw.get("error"), str):
            error = raw["error"]
        elif isinstance(raw.get("reason"), str) and status not in {"completed", "started"}:
            error = raw["reason"]
        http = raw.get("http") if isinstance(raw.get("http"), dict) else None
        if http and http.get("ok") is False and not error:
            error = f"HTTP {http.get('status_code')}: step failed"

        if ntype == "Split":
            parallel_open = True
            out.append(
                TimelineStep(
                    id=node_id or "split",
                    kind="Split",
                    title=f"Split {node_id}".strip(),
                    status=status,
                    detail={"type": ntype},
                )
            )
            continue

        if ntype == "Merge":
            parallel_open = False
            out.append(
                TimelineStep(
                    id=node_id or "merge",
                    kind="Merge",
                    title=f"Merge {node_id}".strip(),
                    status=status,
                    error=error,
                    detail={
                        "type": ntype,
                        "policy_mode": raw.get("policy_mode"),
                        "fail_fast": raw.get("fail_fast"),
                        "ignore_failures": raw.get("ignore_failures"),
                        "reason": raw.get("reason"),
                    },
                )
            )
            continue

        kind = "Activity" if ntype in {"HTTP"} else ntype
        step = TimelineStep(
            id=node_id or f"{ntype.lower()}-{len(out)}",
            kind=kind,
            title=f"{ntype} {node_id}".strip(),
            status=status,
            parallel_group=group_label if parallel_open and kind == "Activity" else None,
            activity_name="http_request" if ntype == "HTTP" else None,
            error=error,
            detail={k: v for k, v in raw.items() if k not in {"id", "type", "status"}},
        )
        out.append(step)
    return out


def merge_timelines(
    *,
    ir_steps: list[TimelineStep] | None,
    activity_steps: list[TimelineStep],
) -> tuple[list[TimelineStep], str]:
    """Prefer IR cursor steps when present; else activity history."""
    if ir_steps:
        # Attach history errors onto matching HTTP/activity rows when missing.
        by_name = [s for s in activity_steps if s.status == "failed" and s.error]
        if by_name:
            for step in ir_steps:
                if step.error:
                    continue
                if step.kind == "Activity" and step.status == "failed" and by_name:
                    step.error = by_name[0].error
        return ir_steps, "ir_steps+history"
    return activity_steps, "history"


def build_run_timeline(
    history: WorkflowHistory,
    *,
    result_steps: list[dict[str, Any]] | None = None,
) -> RunTimeline:
    events = list(history.events)
    activity_steps = timeline_from_activity_history(events)
    ir_steps = timeline_from_ir_steps(result_steps) if result_steps else None
    steps, source = merge_timelines(ir_steps=ir_steps, activity_steps=activity_steps)
    groups = sorted({s.parallel_group for s in steps if s.parallel_group})
    return RunTimeline(
        steps=steps,
        history_events=history_event_slice(events),
        source=source,
        parallel_groups=groups,
    )


async def fetch_workflow_history(
    client: Client,
    *,
    workflow_id: str,
    run_id: str | None = None,
) -> WorkflowHistory:
    handle = client.get_workflow_handle(workflow_id, run_id=run_id)
    return await handle.fetch_history()


async def cancel_flowforge_run(
    client: Client,
    *,
    workflow_id: str,
    run_id: str | None = None,
    reason: str = "",
) -> None:
    handle = client.get_workflow_handle(workflow_id, run_id=run_id)
    await handle.cancel(reason=reason)


async def terminate_flowforge_run(
    client: Client,
    *,
    workflow_id: str,
    run_id: str | None = None,
    reason: str | None = None,
) -> None:
    handle = client.get_workflow_handle(workflow_id, run_id=run_id)
    await handle.terminate(reason=reason)
