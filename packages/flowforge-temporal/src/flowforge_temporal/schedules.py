"""Temporal Schedule helpers for Flowforge (004 / E1).

Authority is Temporal Schedule APIs — no custom cron runner in Workers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleCalendarSpec,
    ScheduleHandle,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleRange,
    ScheduleSpec,
    ScheduleState,
)
from temporalio.common import Priority

from flowforge_temporal.search_attributes import run_search_attributes
from flowforge_temporal.start import FLOWFORGE_FLOW_NAME

OverlapName = Literal["skip"]

_OVERLAP_MAP: dict[str, ScheduleOverlapPolicy] = {
    "skip": ScheduleOverlapPolicy.SKIP,
}


class ScheduleValidationError(ValueError):
    """Invalid cadence, timezone, or overlap for a Flowforge schedule."""


@dataclass(frozen=True)
class DailyCadence:
    hour: int
    minute: int = 0


@dataclass(frozen=True)
class ScheduleCreateResult:
    schedule_id: str
    handle: ScheduleHandle
    next_action_times: tuple[datetime, ...]
    overlap: ScheduleOverlapPolicy
    timezone: str
    paused: bool


def map_overlap_policy(name: str) -> ScheduleOverlapPolicy:
    """Map product overlap name → Temporal OverlapPolicy (T003)."""
    key = (name or "").strip().lower()
    try:
        return _OVERLAP_MAP[key]
    except KeyError as exc:
        raise ScheduleValidationError(
            f"Unsupported overlap policy {name!r}; MVP supports 'skip'"
        ) from exc


def validate_timezone(name: str) -> str:
    """Reject unknown IANA timezones (spec edge case)."""
    tz_name = (name or "").strip()
    if not tz_name:
        raise ScheduleValidationError("timezone is required")
    try:
        ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ScheduleValidationError(f"Invalid timezone: {tz_name}") from exc
    return tz_name


def build_daily_calendar_spec(*, hour: int, minute: int = 0) -> ScheduleCalendarSpec:
    if not (0 <= hour <= 23):
        raise ScheduleValidationError("hour must be 0–23")
    if not (0 <= minute <= 59):
        raise ScheduleValidationError("minute must be 0–59")
    return ScheduleCalendarSpec(
        hour=(ScheduleRange(hour),),
        minute=(ScheduleRange(minute),),
        second=(ScheduleRange(0),),
    )


def preview_daily_fires(
    *,
    timezone: str,
    hour: int,
    minute: int = 0,
    count: int = 5,
    from_time: datetime | None = None,
) -> list[datetime]:
    """
    Preview the next daily fire times in the given timezone (UI before Create).

    Pure calendar math — does not call Temporal. Create response also returns
    Temporal DescribeSchedule next_action_times when available.
    """
    tz_name = validate_timezone(timezone)
    if count < 1 or count > 20:
        raise ScheduleValidationError("count must be 1–20")
    if not (0 <= hour <= 23) or not (0 <= minute <= 59):
        raise ScheduleValidationError("hour/minute out of range")

    tz = ZoneInfo(tz_name)
    now = from_time.astimezone(tz) if from_time is not None else datetime.now(tz)
    candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= now:
        candidate = candidate + timedelta(days=1)

    fires: list[datetime] = []
    cursor = candidate
    for _ in range(count):
        fires.append(cursor)
        cursor = cursor + timedelta(days=1)
    return fires


def build_schedule(
    *,
    task_queue: str,
    workflow_id: str,
    tenant_id: str,
    flow_id: str,
    flow_version: str,
    ir: dict[str, Any],
    timezone: str,
    hour: int,
    minute: int = 0,
    overlap: str = "skip",
    note: str | None = None,
) -> Schedule:
    """Assemble a Temporal Schedule that starts FlowforgeFlow with Skip overlap."""
    tz_name = validate_timezone(timezone)
    overlap_policy = map_overlap_policy(overlap)
    calendar = build_daily_calendar_spec(hour=hour, minute=minute)
    memo = {
        "flow_id": flow_id,
        "flow_version": flow_version,
        "trigger": "schedule",
        "tenant_id": tenant_id,
    }
    if note:
        memo["schedule_name"] = note

    return Schedule(
        action=ScheduleActionStartWorkflow(
            FLOWFORGE_FLOW_NAME,
            ir,
            id=workflow_id,
            task_queue=task_queue,
            typed_search_attributes=run_search_attributes(
                tenant_id=tenant_id,
                flow_id=flow_id,
                flow_version=flow_version,
            ),
            priority=Priority(fairness_key=tenant_id),
            memo=memo,
        ),
        spec=ScheduleSpec(
            calendars=[calendar],
            time_zone_name=tz_name,
        ),
        policy=SchedulePolicy(overlap=overlap_policy),
        state=ScheduleState(note=note or "", paused=False),
    )


async def create_flowforge_schedule(
    client: Client,
    *,
    schedule_id: str,
    task_queue: str,
    workflow_id: str,
    tenant_id: str,
    flow_id: str,
    flow_version: str,
    ir: dict[str, Any],
    timezone: str,
    hour: int,
    minute: int = 0,
    overlap: str = "skip",
    name: str | None = None,
    memo: dict[str, Any] | None = None,
) -> ScheduleCreateResult:
    """Create a Temporal Schedule via client.create_schedule (no Worker cron)."""
    schedule = build_schedule(
        task_queue=task_queue,
        workflow_id=workflow_id,
        tenant_id=tenant_id,
        flow_id=flow_id,
        flow_version=flow_version,
        ir=ir,
        timezone=timezone,
        hour=hour,
        minute=minute,
        overlap=overlap,
        note=name,
    )
    schedule_memo = {
        "tenant_id": tenant_id,
        "flow_id": flow_id,
        "flow_version": flow_version,
        "name": name or schedule_id,
        "overlap": overlap,
        "timezone": timezone,
        **(memo or {}),
    }
    handle = await client.create_schedule(
        schedule_id,
        schedule,
        memo=schedule_memo,
        search_attributes=run_search_attributes(
            tenant_id=tenant_id,
            flow_id=flow_id,
            flow_version=flow_version,
        ),
    )
    next_times: tuple[datetime, ...] = ()
    paused = False
    try:
        desc = await handle.describe()
        next_times = tuple(desc.info.next_action_times)
        paused = bool(desc.schedule.state.paused) if desc.schedule else False
    except Exception:
        # Preview still available via local calendar math in the BFF.
        next_times = tuple(
            preview_daily_fires(
                timezone=timezone, hour=hour, minute=minute, count=5
            )
        )
    return ScheduleCreateResult(
        schedule_id=schedule_id,
        handle=handle,
        next_action_times=next_times,
        overlap=map_overlap_policy(overlap),
        timezone=timezone,
        paused=paused,
    )


def _typed_sa_dict(typed: Any) -> dict[str, Any]:
    if not typed:
        return {}
    out: dict[str, Any] = {}
    for pair in typed:
        out[pair.key.name] = pair.value
    return out


async def list_flowforge_schedules(
    client: Client,
    *,
    tenant_id: str | None = None,
) -> list[dict[str, Any]]:
    """List schedules; optionally filter by TenantId Search Attribute."""
    items: list[dict[str, Any]] = []
    async for entry in await client.list_schedules():
        paused = False
        note = None
        if entry.schedule and entry.schedule.state:
            paused = bool(entry.schedule.state.paused)
            note = entry.schedule.state.note
        sa = _typed_sa_dict(entry.typed_search_attributes)
        if tenant_id and sa.get("TenantId") not in (None, tenant_id):
            continue
        items.append(
            {
                "schedule_id": entry.id,
                "paused": paused,
                "note": note,
                "search_attributes": sa,
            }
        )
    return items

async def pause_flowforge_schedule(client: Client, schedule_id: str, *, note: str | None = None) -> None:
    """T001 pause wrapper (UI wiring is E2 / T004)."""
    handle = client.get_schedule_handle(schedule_id)
    await handle.pause(note=note or "Paused from Flowforge BFF")


async def unpause_flowforge_schedule(
    client: Client, schedule_id: str, *, note: str | None = None
) -> None:
    """T001 resume wrapper (UI wiring is E2 / T004)."""
    handle = client.get_schedule_handle(schedule_id)
    await handle.unpause(note=note or "Resumed from Flowforge BFF")


async def describe_flowforge_schedule(client: Client, schedule_id: str) -> dict[str, Any]:
    handle = client.get_schedule_handle(schedule_id)
    desc = await handle.describe()
    overlap = None
    timezone = None
    note = None
    paused = False
    if desc.schedule:
        if desc.schedule.policy:
            overlap = desc.schedule.policy.overlap.name if desc.schedule.policy.overlap else None
        if desc.schedule.spec:
            timezone = desc.schedule.spec.time_zone_name
        if desc.schedule.state:
            note = desc.schedule.state.note
            paused = bool(desc.schedule.state.paused)
    return {
        "schedule_id": desc.id,
        "paused": paused,
        "note": note,
        "overlap": overlap,
        "timezone": timezone,
        "next_action_times": [t.isoformat() for t in desc.info.next_action_times],
        "num_actions_skipped_overlap": desc.info.num_actions_skipped_overlap,
        "running_actions": len(desc.info.running_actions),
    }


def assert_skip_overlap(policy: SchedulePolicy | ScheduleOverlapPolicy) -> None:
    """Test helper: ensure Skip maps to Temporal SKIP."""
    value = policy.overlap if isinstance(policy, SchedulePolicy) else policy
    if value is not ScheduleOverlapPolicy.SKIP:
        raise AssertionError(f"expected SKIP overlap, got {value!r}")


__all__ = [
    "DailyCadence",
    "ScheduleCreateResult",
    "ScheduleValidationError",
    "assert_skip_overlap",
    "build_daily_calendar_spec",
    "build_schedule",
    "create_flowforge_schedule",
    "describe_flowforge_schedule",
    "list_flowforge_schedules",
    "map_overlap_policy",
    "pause_flowforge_schedule",
    "preview_daily_fires",
    "unpause_flowforge_schedule",
    "validate_timezone",
]
