"""Critical-path F1: Visibility list by FlowId + Describe detail."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from flowforge_temporal.visibility import RunDescribeRow, RunListRow


def _cfg() -> Any:
    class _Cfg:
        task_queue = "flowforge-dev"

        def public_dict(self) -> dict[str, Any]:
            return {"task_queue": self.task_queue}

    return _Cfg()


def test_list_runs_filters_by_flow_id(client: TestClient) -> None:
    row = RunListRow(
        workflow_id="wf-1",
        run_id="run-1",
        workflow_type="FlowforgeFlow",
        status="RUNNING",
        start_time=datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc),
        close_time=None,
        task_queue="flowforge",
        tenant_id="acme",
        flow_id="flow-abc",
        flow_version="1",
        source="visibility",
    )

    with (
        patch("app.runs.load_temporal_config", return_value=_cfg()),
        patch("app.runs.connect_temporal_client", new_callable=AsyncMock) as connect,
        patch("app.runs.list_flowforge_runs", new_callable=AsyncMock) as list_runs,
    ):
        connect.return_value = object()
        list_runs.return_value = [row]
        response = client.get(
            "/api/runs",
            params={"tenant_id": "acme", "flow_id": "flow-abc"},
        )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["items"][0]["workflow_id"] == "wf-1"
    assert body["items"][0]["flow_id"] == "flow-abc"
    assert body["items"][0]["source"] == "visibility"
    assert "eventually" in body["consistency_note"].lower()
    assert "secrets" in body["consistency_note"].lower()
    kwargs = list_runs.await_args.kwargs
    assert kwargs["tenant_id"] == "acme"
    assert kwargs["flow_id"] == "flow-abc"


def test_get_run_uses_describe(client: TestClient) -> None:
    row = RunDescribeRow(
        workflow_id="wf-1",
        run_id="run-1",
        workflow_type="FlowforgeFlow",
        status="COMPLETED",
        start_time=datetime(2026, 12, 14, 10, 0, tzinfo=timezone.utc),
        close_time=datetime(2026, 12, 14, 10, 1, tzinfo=timezone.utc),
        task_queue="flowforge",
        history_length=12,
        tenant_id="acme",
        flow_id="flow-abc",
        flow_version="1",
        search_attributes={
            "TenantId": "acme",
            "FlowId": "flow-abc",
            "FlowVersion": "1",
        },
        source="describe",
    )

    from flowforge_temporal.history import RunTimeline

    empty_timeline = RunTimeline(
        steps=[], history_events=[], source="history", parallel_groups=[]
    )

    with (
        patch("app.runs.load_temporal_config", return_value=_cfg()),
        patch("app.runs.connect_temporal_client", new_callable=AsyncMock) as connect,
        patch("app.runs.describe_flowforge_run", new_callable=AsyncMock) as describe,
        patch("app.runs.fetch_workflow_history", new_callable=AsyncMock) as fetch_hist,
        patch("app.runs._maybe_result_steps", new_callable=AsyncMock) as result_steps,
        patch("app.runs.build_run_timeline", return_value=empty_timeline),
    ):
        connect.return_value = object()
        describe.return_value = row
        fetch_hist.return_value = object()
        result_steps.return_value = None
        response = client.get("/api/runs/wf-1", params={"run_id": "run-1"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "describe"
    assert body["history_length"] == 12
    assert body["search_attributes"]["FlowId"] == "flow-abc"
    assert "Authoritative" in body["consistency_note"]
    kwargs = describe.await_args.kwargs
    assert kwargs["workflow_id"] == "wf-1"
    assert kwargs["run_id"] == "run-1"


def test_list_runs_missing_temporal_config(client: TestClient, monkeypatch: Any) -> None:
    from flowforge_temporal import TemporalConfigError

    def _raise() -> None:
        raise TemporalConfigError("missing credentials. No silent fallback.")

    monkeypatch.setattr("app.runs.load_temporal_config", _raise)
    response = client.get("/api/runs", params={"flow_id": "flow-abc"})
    assert response.status_code == 503
