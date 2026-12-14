"""Critical-path C5: publish gate blocks illegal Merge JoinPolicy graphs."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _split_merge_draft(*, n_of_m: int | None = None, inbound: int = 2) -> dict:
    policy: dict = {
        "mode": "n_of_m" if n_of_m is not None else "wait_all",
        "n_of_m": n_of_m,
        "fail_fast": True,
        "ignore_failures": False,
        "per_branch_timeout_seconds": 600,
        "overall_timeout_seconds": 1800,
    }
    nodes = [
        {"id": "n-manual", "type": "Manual", "data": {"label": "Start"}},
        {
            "id": "n-split",
            "type": "Split",
            "data": {"paths": ["PATH A", "PATH B", "PATH C"]},
        },
        {"id": "n-merge", "type": "Merge", "data": {"join_policy": policy}},
        {"id": "n-end", "type": "End"},
    ]
    edges = [
        {"id": "e0", "source": "n-manual", "target": "n-split"},
        {"id": "e-me", "source": "n-merge", "target": "n-end"},
    ]
    for index in range(max(inbound, 2)):
        nid = f"n-b{index}"
        if index < inbound:
            nodes.append(
                {
                    "id": nid,
                    "type": "Wait",
                    "data": {"duration_seconds": 0.01},
                }
            )
            edges.append(
                {
                    "id": f"e-s-{index}",
                    "source": "n-split",
                    "target": nid,
                    "pathLabel": f"PATH {chr(ord('A') + index)}",
                }
            )
            edges.append({"id": f"e-b-{index}", "source": nid, "target": "n-merge"})
        else:
            nodes.append({"id": nid, "type": "End"})
            edges.append(
                {
                    "id": f"e-s-{index}",
                    "source": "n-split",
                    "target": nid,
                    "pathLabel": f"PATH {chr(ord('A') + index)}",
                }
            )
    return {"nodes": nodes, "edges": edges}


def test_publish_wait_all_fail_fast_timeouts(client: TestClient) -> None:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "Join wait-all",
            "draft_graph": _split_merge_draft(inbound=2),
        },
    )
    assert create.status_code == 201
    flow_id = create.json()["id"]
    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={"changelog": "c5"})
    assert publish.status_code == 201, publish.text
    merge = next(n for n in publish.json()["ir"]["nodes"] if n["type"] == "Merge")
    assert merge["config"]["join_policy"]["mode"] == "wait_all"
    assert merge["config"]["join_policy"]["fail_fast"] is True
    assert merge["config"]["join_policy"]["per_branch_timeout_seconds"] == 600.0


def test_publish_blocks_n_gt_m(client: TestClient) -> None:
    create = client.post(
        "/api/flows",
        json={
            "tenant_id": "acme",
            "name": "Bad N of M",
            "draft_graph": _split_merge_draft(n_of_m=9, inbound=2),
        },
    )
    flow_id = create.json()["id"]
    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={})
    assert publish.status_code == 422
    errors = publish.json()["detail"]["errors"]
    assert any("N=9" in e and "M=2" in e for e in errors)


def test_publish_blocks_zero_inbound_merge(client: TestClient) -> None:
    draft = {
        "nodes": [
            {"id": "n-manual", "type": "Manual"},
            {"id": "n-split", "type": "Split", "data": {"paths": ["PATH A", "PATH B"]}},
            {"id": "n-a", "type": "Wait", "data": {"duration_seconds": 0.01}},
            {"id": "n-b", "type": "Wait", "data": {"duration_seconds": 0.01}},
            {
                "id": "n-merge",
                "type": "Merge",
                "data": {"join_policy": {"mode": "wait_all"}},
            },
            {"id": "n-end-a", "type": "End"},
            {"id": "n-end-b", "type": "End"},
            {"id": "n-end", "type": "End"},
        ],
        "edges": [
            {"source": "n-manual", "target": "n-split"},
            {"source": "n-split", "target": "n-a", "pathLabel": "PATH A"},
            {"source": "n-split", "target": "n-b", "pathLabel": "PATH B"},
            {"source": "n-a", "target": "n-end-a"},
            {"source": "n-b", "target": "n-end-b"},
            {"source": "n-merge", "target": "n-end"},
        ],
    }
    create = client.post(
        "/api/flows",
        json={"tenant_id": "acme", "name": "Zero inbound", "draft_graph": draft},
    )
    flow_id = create.json()["id"]
    publish = client.post(f"/api/flows/{flow_id}/publish?tenant_id=acme", json={})
    assert publish.status_code == 422
    errors = publish.json()["detail"]["errors"]
    assert any("zero inbound" in e for e in errors)
