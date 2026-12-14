"""Critical-path E1: Skip overlap maps to Temporal ScheduleOverlapPolicy.SKIP."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from temporalio.client import ScheduleOverlapPolicy

from flowforge_temporal.schedules import (
    ScheduleValidationError,
    assert_skip_overlap,
    build_schedule,
    map_overlap_policy,
    preview_daily_fires,
    validate_timezone,
)


def test_map_skip_overlap_to_temporal_skip() -> None:
    policy = map_overlap_policy("skip")
    assert policy is ScheduleOverlapPolicy.SKIP
    assert_skip_overlap(policy)


def test_build_schedule_uses_skip_and_kolkata_calendar() -> None:
    schedule = build_schedule(
        task_queue="flowforge-dev",
        workflow_id="sched-nightly",
        tenant_id="acme",
        flow_id="11111111-1111-1111-1111-111111111111",
        flow_version="1",
        ir={"nodes": []},
        timezone="Asia/Kolkata",
        hour=2,
        minute=0,
        overlap="skip",
        note="Nightly sync",
    )
    assert schedule.policy.overlap is ScheduleOverlapPolicy.SKIP
    assert schedule.spec.time_zone_name == "Asia/Kolkata"
    assert len(schedule.spec.calendars) == 1
    cal = schedule.spec.calendars[0]
    assert cal.hour[0].start == 2
    assert cal.minute[0].start == 0


def test_preview_daily_fires_kolkata() -> None:
    # Fixed "now" just after 02:00 so next fire is tomorrow 02:00 IST.
    now = datetime(2026, 12, 14, 3, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    fires = preview_daily_fires(
        timezone="Asia/Kolkata",
        hour=2,
        minute=0,
        count=3,
        from_time=now,
    )
    assert len(fires) == 3
    assert fires[0] == datetime(2026, 12, 15, 2, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert fires[1].day == 16
    assert all(f.tzinfo == ZoneInfo("Asia/Kolkata") for f in fires)


def test_invalid_timezone_rejected() -> None:
    with pytest.raises(ScheduleValidationError, match="Invalid timezone"):
        validate_timezone("Not/AZone")


def test_unsupported_overlap_rejected() -> None:
    with pytest.raises(ScheduleValidationError, match="Unsupported overlap"):
        map_overlap_policy("buffer_all")
