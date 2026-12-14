"""Critical-path F2: timeline from history/IR + Cancel/Terminate."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from flowforge_temporal.history import RunTimeline, TimelineStep, HistoryEventSlice
from flowforge_temporal.visibility import RunDescribeRow


def _cfg() -> Any:
    class _Cfg:
        task_queue = "flowforge-dev"

        def public_dict(self) -> dict[str, Any]:
            return {"task_queue": self.task_queue}

    return _Cfg()


def _describe_row(*, status: str = "RUNNING") -> RunDescribeRow:
    return RunDescribeRow(
        workflow_id="wf-vendor",
        run_id="run-1",
        workflow_type="FlowforgeFlow",
        status=status,
        start_time=datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc),
        close_time=None,
        task_queue="flowforge",
        history_length=20,
        tenant_id="acme",
        flow_id="flow-vendor",
        flow_version="3",
        search_attributes={
            "TenantId": "acme",
            "FlowId": "flow-vendor",
            "FlowVersion": "3",
        },
        source="describe",
    )


def _timeline() -> RunTimeline:
    return RunTimeline(
        steps=[
            TimelineStep(id="split1", kind="Split", title="Split split1", status="started"),
            TimelineStep(
                id="b1",
                kind="Activity",
                title="HTTP b1",
                status="completed",
                parallel_group="parallel-1",
            ),
            TimelineStep(
                id="b2",
                kind="Activity",
                title="HTTP b2",
                status="failed",
                parallel_group="parallel-1",
                error="connection refused",
            ),
            TimelineStep(
                id="merge1",
                kind="Merge",
                title="Merge merge1",
                status="failed",
                error="fail fast",
            ),
        ],
        history_events=[
            HistoryEventSlice(
                event_id=8,
                event_type="EVENT_TYPE_ACTIVITY_TASK_FAILED",
                event_time=datetime(2026, 12, 14, 10, 1, tzinfo=timezone.utc),
                summary={"message": "connection refused"},
            )
        ],
        source="ir_steps+history",
        parallel_groups=["parallel-1"],
    )


def test_get_run_includes_timeline_parallel_then_merge(client: TestClient) -> None:
    with (
        patch("app.runs.load_temporal_config", return_value=_cfg()),
        patch("app.runs.connect_temporal_client", new_callable=AsyncMock) as connect,
        patch("app.runs.describe_flowforge_run", new_callable=AsyncMock) as describe,
        patch("app.runs.fetch_workflow_history", new_callable=AsyncMock) as fetch_hist,
        patch("app.runs._maybe_result_steps", new_callable=AsyncMock) as result_steps,
        patch("app.runs.build_run_timeline", return_value=_timeline()) as build,
    ):
        connect.return_value = MagicMock()
        describe.return_value = _describe_row()
        fetch_hist.return_value = object()
        result_steps.return_value = [{"id": "merge1", "type": "Merge", "status": "failed"}]
        response = client.get("/api/runs/wf-vendor", params={"run_id": "run-1"})

    assert response.status_code == 200, response.text
    body = response.json()
    kinds = [s["kind"] for s in body["timeline"]]
    assert kinds == ["Split", "Activity", "Activity", "Merge"]
    assert body["timeline"][1]["parallel_group"] == "parallel-1"
    assert body["timeline"][2]["error"] == "connection refused"
    assert body["can_cancel"] is True
    assert body["can_terminate"] is True
    assert body["history_events"][0]["summary"]["message"] == "connection refused"
    build.assert_called_once()


def test_cancel_and_terminate_call_temporal(client: TestClient) -> None:
    headers = {
        "X-Flowforge-User": "priya",
        "X-Flowforge-Roles": "operator",
    }
    with (
        patch("app.runs.load_temporal_config", return_value=_cfg()),
        patch("app.runs.connect_temporal_client", new_callable=AsyncMock) as connect,
        patch("app.runs.cancel_flowforge_run", new_callable=AsyncMock) as cancel,
        patch("app.runs.terminate_flowforge_run", new_callable=AsyncMock) as terminate,
    ):
        connect.return_value = object()
        cancel_res = client.post(
            "/api/runs/wf-stuck/cancel",
            headers=headers,
            json={"reason": "stuck", "run_id": "r1"},
        )
        term_res = client.post(
            "/api/runs/wf-stuck/terminate",
            headers=headers,
            json={"reason": "force", "run_id": "r1"},
        )

    assert cancel_res.status_code == 200, cancel_res.text
    assert cancel_res.json()["action"] == "cancel"
    assert cancel_res.json()["actor"] == "priya"
    cancel.assert_awaited_once()
    assert cancel.await_args.kwargs["workflow_id"] == "wf-stuck"
    assert cancel.await_args.kwargs["reason"] == "stuck"

    assert term_res.status_code == 200, term_res.text
    assert term_res.json()["action"] == "terminate"
    terminate.assert_awaited_once()
    assert terminate.await_args.kwargs["reason"] == "force"


def test_cancel_forbidden_without_operator(client: TestClient) -> None:
    response = client.post(
        "/api/runs/wf-stuck/cancel",
        headers={"X-Flowforge-Roles": "editor"},
        json={"reason": "nope"},
    )
    assert response.status_code == 403
