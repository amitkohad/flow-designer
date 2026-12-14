"""Critical-path Visibility List Filter builder (F1 / T001–T002)."""

from __future__ import annotations

import pytest

from flowforge_temporal.visibility import build_runs_list_query, quote_list_filter_value


def test_quote_escapes_embedded_quotes() -> None:
    assert quote_list_filter_value('a"b') == '"a\\"b"'


def test_build_query_filters_by_flow_id() -> None:
    query = build_runs_list_query(tenant_id="acme", flow_id="flow-123")
    assert query == 'TenantId = "acme" AND FlowId = "flow-123"'


def test_build_query_includes_status_and_version() -> None:
    query = build_runs_list_query(
        tenant_id="acme",
        flow_id="flow-123",
        flow_version="2",
        status="failed",
    )
    assert (
        query
        == 'TenantId = "acme" AND FlowId = "flow-123" AND FlowVersion = "2" '
        'AND ExecutionStatus = "Failed"'
    )


def test_build_query_rejects_unknown_status() -> None:
    with pytest.raises(ValueError, match="Unsupported ExecutionStatus"):
        build_runs_list_query(status="bogus")


def test_empty_filters_return_none() -> None:
    assert build_runs_list_query() is None
