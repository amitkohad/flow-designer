"""IR schema constants for linear nodes + canvas Split/Merge (B2 / C3)."""

from __future__ import annotations

IR_SCHEMA_VERSION = "flowforge.ir.v0"

NODE_TYPE_MANUAL = "Manual"
NODE_TYPE_HTTP = "HTTP"
NODE_TYPE_NOTIFY = "Notify"
NODE_TYPE_WAIT = "Wait"
NODE_TYPE_END = "End"
NODE_TYPE_SPLIT = "Split"
NODE_TYPE_MERGE = "Merge"
NODE_TYPE_HUMAN_APPROVAL = "HumanApproval"

LINEAR_NODE_TYPES = frozenset(
    {
        NODE_TYPE_MANUAL,
        NODE_TYPE_HTTP,
        NODE_TYPE_NOTIFY,
        NODE_TYPE_WAIT,
        NODE_TYPE_END,
    }
)

CANVAS_NODE_TYPES = frozenset(
    LINEAR_NODE_TYPES
    | {
        NODE_TYPE_SPLIT,
        NODE_TYPE_MERGE,
        NODE_TYPE_HUMAN_APPROVAL,
    }
)

# Default Split BranchEdge path pills (C3 / US3).
PATH_LABEL_A = "PATH A"
PATH_LABEL_B = "PATH B"
PATH_LABEL_C = "PATH C"
DEFAULT_SPLIT_PATH_LABELS = (PATH_LABEL_A, PATH_LABEL_B, PATH_LABEL_C)

# JoinPolicy presets (C5 interpreter; serialized on Merge config).
JOIN_POLICY_WAIT_ALL = "wait_all"
JOIN_POLICY_WAIT_ANY = "wait_any"
JOIN_POLICY_N_OF_M = "n_of_m"
JOIN_POLICY_FAIL_FAST = "fail_fast"
JOIN_POLICY_IGNORE_FAILURES = "ignore_failures"

DEFAULT_JOIN_POLICY: dict[str, object] = {
    "mode": JOIN_POLICY_WAIT_ALL,
    "n_of_m": None,
    "fail_fast": False,
    "ignore_failures": False,
    "per_branch_timeout_seconds": None,
    "overall_timeout_seconds": None,
}

# Accept common designer aliases when compiling drafts.
NODE_TYPE_ALIASES: dict[str, str] = {
    "manual": NODE_TYPE_MANUAL,
    "manualstart": NODE_TYPE_MANUAL,
    "manual_start": NODE_TYPE_MANUAL,
    "start": NODE_TYPE_MANUAL,
    "http": NODE_TYPE_HTTP,
    "httprequest": NODE_TYPE_HTTP,
    "notify": NODE_TYPE_NOTIFY,
    "notification": NODE_TYPE_NOTIFY,
    "email": NODE_TYPE_NOTIFY,
    "slack": NODE_TYPE_NOTIFY,
    "wait": NODE_TYPE_WAIT,
    "delay": NODE_TYPE_WAIT,
    "end": NODE_TYPE_END,
    "split": NODE_TYPE_SPLIT,
    "merge": NODE_TYPE_MERGE,
    "humanapproval": NODE_TYPE_HUMAN_APPROVAL,
    "human_approval": NODE_TYPE_HUMAN_APPROVAL,
    "approval": NODE_TYPE_HUMAN_APPROVAL,
}
