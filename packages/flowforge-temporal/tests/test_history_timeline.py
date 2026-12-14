"""Critical-path F2: history → timeline with parallel Activities + Merge + errors."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flowforge_temporal.history import (
    TimelineStep,
    build_run_timeline,
    timeline_from_activity_history,
    timeline_from_ir_steps,
)
from temporalio.api.common.v1 import ActivityType
from temporalio.api.enums.v1 import EventType
from temporalio.api.failure.v1 import Failure
from temporalio.api.history.v1 import (
    ActivityTaskCompletedEventAttributes,
    ActivityTaskFailedEventAttributes,
    ActivityTaskScheduledEventAttributes,
    ActivityTaskStartedEventAttributes,
    HistoryEvent,
)
from temporalio.client import WorkflowHistory
from google.protobuf.timestamp_pb2 import Timestamp


def _ts(dt: datetime) -> Timestamp:
    t = Timestamp()
    t.FromDatetime(dt)
    return t


def _sched(event_id: int, activity_id: str, name: str, when: datetime) -> HistoryEvent:
    ev = HistoryEvent(
        event_id=event_id,
        event_type=EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED,
        event_time=_ts(when),
    )
    ev.activity_task_scheduled_event_attributes.CopyFrom(
        ActivityTaskScheduledEventAttributes(
            activity_id=activity_id,
            activity_type=ActivityType(name=name),
        )
    )
    return ev


def _started(event_id: int, scheduled: int, when: datetime) -> HistoryEvent:
    ev = HistoryEvent(
        event_id=event_id,
        event_type=EventType.EVENT_TYPE_ACTIVITY_TASK_STARTED,
        event_time=_ts(when),
    )
    ev.activity_task_started_event_attributes.CopyFrom(
        ActivityTaskStartedEventAttributes(scheduled_event_id=scheduled)
    )
    return ev


def _completed(event_id: int, scheduled: int, when: datetime) -> HistoryEvent:
    ev = HistoryEvent(
        event_id=event_id,
        event_type=EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED,
        event_time=_ts(when),
    )
    ev.activity_task_completed_event_attributes.CopyFrom(
        ActivityTaskCompletedEventAttributes(scheduled_event_id=scheduled)
    )
    return ev


def _failed(event_id: int, scheduled: int, when: datetime, message: str) -> HistoryEvent:
    ev = HistoryEvent(
        event_id=event_id,
        event_type=EventType.EVENT_TYPE_ACTIVITY_TASK_FAILED,
        event_time=_ts(when),
    )
    ev.activity_task_failed_event_attributes.CopyFrom(
        ActivityTaskFailedEventAttributes(
            scheduled_event_id=scheduled,
            failure=Failure(message=message),
        )
    )
    return ev


def test_parallel_activities_share_group() -> None:
    t0 = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)
    events = [
        _sched(1, "a1", "http_request", t0),
        _sched(2, "a2", "http_request", t0 + timedelta(milliseconds=5)),
        _started(3, 1, t0 + timedelta(milliseconds=10)),
        _started(4, 2, t0 + timedelta(milliseconds=12)),
        _completed(5, 1, t0 + timedelta(seconds=1)),
        _completed(6, 2, t0 + timedelta(seconds=1, milliseconds=50)),
    ]
    steps = timeline_from_activity_history(events)
    assert len(steps) == 2
    assert steps[0].parallel_group is not None
    assert steps[0].parallel_group == steps[1].parallel_group
    assert steps[0].status == "completed"


def test_failed_activity_exposes_error() -> None:
    t0 = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)
    events = [
        _sched(1, "a1", "http_request", t0),
        _started(2, 1, t0),
        _failed(3, 1, t0 + timedelta(seconds=1), "connection refused"),
    ]
    steps = timeline_from_activity_history(events)
    assert steps[0].status == "failed"
    assert steps[0].error == "connection refused"


def test_ir_steps_show_parallel_then_merge() -> None:
    raw = [
        {"id": "n1", "type": "Manual", "status": "started"},
        {"id": "split1", "type": "Split", "status": "started"},
        {"id": "b1", "type": "HTTP", "status": "completed", "http": {"ok": True, "status_code": 200}},
        {"id": "b2", "type": "HTTP", "status": "completed", "http": {"ok": True, "status_code": 200}},
        {
            "id": "merge1",
            "type": "Merge",
            "status": "completed",
            "policy_mode": "wait_all",
        },
        {"id": "end", "type": "End", "status": "completed"},
    ]
    steps = timeline_from_ir_steps(raw)
    kinds = [s.kind for s in steps]
    assert kinds == ["Manual", "Split", "Activity", "Activity", "Merge", "End"]
    assert steps[2].parallel_group == steps[3].parallel_group == "parallel-1"
    assert steps[4].kind == "Merge"


def test_build_run_timeline_prefers_ir_steps() -> None:
    t0 = datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc)
    history = WorkflowHistory(
        workflow_id="wf-1",
        events=[
            _sched(1, "a1", "http_request", t0),
            _failed(2, 1, t0 + timedelta(seconds=1), "boom"),
        ],
    )
    timeline = build_run_timeline(
        history,
        result_steps=[
            {"id": "split1", "type": "Split", "status": "started"},
            {
                "id": "b1",
                "type": "HTTP",
                "status": "failed",
                "http": {"ok": False, "status_code": 500},
            },
            {"id": "merge1", "type": "Merge", "status": "failed", "reason": "fail fast"},
        ],
    )
    assert timeline.source.startswith("ir_steps")
    assert any(s.kind == "Merge" for s in timeline.steps)
    failed = next(s for s in timeline.steps if s.id == "b1")
    assert failed.error
    assert any(e.event_type.endswith("ACTIVITY_TASK_FAILED") for e in timeline.history_events)
