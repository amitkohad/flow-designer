"""Critical-path E1: Schedule BFF create/preview + Skip overlap via Temporal APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from temporalio.client import ScheduleOverlapPolicy


def _linear_draft() -> dict:
    return {
        "nodes": [
            {"id": "n1", "type": "Manual", "data": {"label": "Start"}},
            {"id": "n2", "type": "HTTP", "data": {"method": "GET", "url": "https://example.test/sync"}},
            {"id": "n3", "type": "End"},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
        ],
    }


def _publish_nightly(client: TestClient) -> tuple[str, int]:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "Nightly sync",
            "draft_graph": _linear_draft(),
        },
    )
    assert create.status_code == 201, create.text
    flow_id = create.json()["id"]
    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={"changelog": "v1 nightly"})
    assert publish.status_code == 201, publish.text
    return flow_id, publish.json()["version"]


class _Cfg:
    task_queue = "flowforge-dev"

    def public_dict(self) -> dict[str, Any]:
        return {"task_queue": self.task_queue}


def test_preview_daily_kolkata_skip(client: TestClient) -> None:
    response = client.post(
        "/api/schedules/preview",
        json={
            "timezone": "Asia/Kolkata",
            "hour": 2,
            "minute": 0,
            "overlap": "skip",
            "count": 3,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["overlap_policy"] == "SKIP"
    assert body["timezone"] == "Asia/Kolkata"
    assert len(body["next_action_times"]) == 3
    # Each fire is 02:00 in Asia/Kolkata (offset +05:30).
    for iso in body["next_action_times"]:
        dt = datetime.fromisoformat(iso)
        assert dt.astimezone(ZoneInfo("Asia/Kolkata")).hour == 2


def test_preview_invalid_timezone(client: TestClient) -> None:
    response = client.post(
        "/api/schedules/preview",
        json={"timezone": "Mars/Olympus", "hour": 2, "minute": 0},
    )
    assert response.status_code == 422
    assert "timezone" in response.json()["detail"].lower()


def test_create_schedule_uses_temporal_skip_overlap(client: TestClient) -> None:
    flow_id, version = _publish_nightly(client)

    next_fire = datetime(2026, 12, 15, 2, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    create_result = MagicMock()
    create_result.schedule_id = "ff-nightly-sync-abc123"
    create_result.next_action_times = (next_fire,)
    create_result.paused = False
    create_result.overlap = ScheduleOverlapPolicy.SKIP
    create_result.timezone = "Asia/Kolkata"

    with (
        patch("app.schedules.load_temporal_config", return_value=_Cfg()),
        patch("app.schedules.connect_temporal_client", new_callable=AsyncMock) as connect,
        patch("app.schedules.create_flowforge_schedule", new_callable=AsyncMock) as create_sched,
    ):
        connect.return_value = object()
        create_sched.return_value = create_result
        response = client.post(
            "/api/schedules",
            json={
                "name": "Nightly sync",
                "tenant_id": "acme",
                "flow_id": flow_id,
                "flow_version": version,
                "timezone": "Asia/Kolkata",
                "hour": 2,
                "minute": 0,
                "overlap": "skip",
            },
        )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["overlap_policy"] == "SKIP"
    assert body["timezone"] == "Asia/Kolkata"
    assert body["flow_version"] == version
    assert body["next_action_times"]
    kwargs = create_sched.await_args.kwargs
    assert kwargs["timezone"] == "Asia/Kolkata"
    assert kwargs["hour"] == 2
    assert kwargs["minute"] == 0
    assert kwargs["overlap"] == "skip"
    assert kwargs["flow_version"] == str(version)
    assert kwargs["task_queue"] == "flowforge-dev"


def test_create_schedule_rejects_unpublished(client: TestClient) -> None:
    create = client.post(
        "/api/flows",
        json={"tenant_id": "acme", "name": "Draft only", "draft_graph": _linear_draft()},
    )
    flow_id = create.json()["id"]
    with (
        patch("app.schedules.load_temporal_config", return_value=_Cfg()),
        patch("app.schedules.connect_temporal_client", new_callable=AsyncMock),
    ):
        response = client.post(
            "/api/schedules",
            json={
                "name": "Bad",
                "tenant_id": "acme",
                "flow_id": flow_id,
                "flow_version": 1,
                "timezone": "Asia/Kolkata",
                "hour": 2,
                "minute": 0,
                "overlap": "skip",
            },
        )
    assert response.status_code == 404
    assert "version" in response.json()["detail"].lower()


def test_skip_overlap_policy_constant() -> None:
    """AC2/AC3: Skip overlap is Temporal ScheduleOverlapPolicy.SKIP (not Worker cron)."""
    from flowforge_temporal.schedules import build_schedule

    schedule = build_schedule(
        task_queue="q",
        workflow_id="wf",
        tenant_id="acme",
        flow_id="f",
        flow_version="1",
        ir={},
        timezone="Asia/Kolkata",
        hour=2,
        overlap="skip",
    )
    assert schedule.policy.overlap is ScheduleOverlapPolicy.SKIP
