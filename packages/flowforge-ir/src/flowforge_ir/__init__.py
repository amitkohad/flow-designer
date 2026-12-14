"""Flowforge IR: linear + Split/Merge + HumanApproval schema, validation, compile."""

from flowforge_ir.compile import compile_draft_to_ir, serialize_canvas_draft
from flowforge_ir.hashing import content_hash_for_ir
from flowforge_ir.human_approval import (
    APPROVAL_UPDATE_NAME,
    DECISION_APPROVE,
    DECISION_REJECT,
    VALID_DECISIONS,
    normalize_assignees,
    normalize_human_approval_config,
    validate_human_approval_config,
)
from flowforge_ir.join_policy import JOIN_MODES, normalize_join_policy
from flowforge_ir.schema import (
    CANVAS_NODE_TYPES,
    DEFAULT_JOIN_POLICY,
    DEFAULT_SPLIT_PATH_LABELS,
    IR_SCHEMA_VERSION,
    JOIN_POLICY_FAIL_FAST,
    JOIN_POLICY_IGNORE_FAILURES,
    JOIN_POLICY_N_OF_M,
    JOIN_POLICY_WAIT_ALL,
    JOIN_POLICY_WAIT_ANY,
    LINEAR_NODE_TYPES,
    NODE_TYPE_END,
    NODE_TYPE_HTTP,
    NODE_TYPE_HUMAN_APPROVAL,
    NODE_TYPE_MANUAL,
    NODE_TYPE_MERGE,
    NODE_TYPE_SPLIT,
    NODE_TYPE_WAIT,
)
from flowforge_ir.validate import (
    IrValidationError,
    validate_canvas_graph,
    validate_linear_graph,
)

__all__ = [
    "APPROVAL_UPDATE_NAME",
    "CANVAS_NODE_TYPES",
    "DECISION_APPROVE",
    "DECISION_REJECT",
    "DEFAULT_JOIN_POLICY",
    "DEFAULT_SPLIT_PATH_LABELS",
    "IR_SCHEMA_VERSION",
    "JOIN_MODES",
    "JOIN_POLICY_FAIL_FAST",
    "JOIN_POLICY_IGNORE_FAILURES",
    "JOIN_POLICY_N_OF_M",
    "JOIN_POLICY_WAIT_ALL",
    "JOIN_POLICY_WAIT_ANY",
    "LINEAR_NODE_TYPES",
    "NODE_TYPE_END",
    "NODE_TYPE_HTTP",
    "NODE_TYPE_HUMAN_APPROVAL",
    "NODE_TYPE_MANUAL",
    "NODE_TYPE_MERGE",
    "NODE_TYPE_SPLIT",
    "NODE_TYPE_WAIT",
    "VALID_DECISIONS",
    "IrValidationError",
    "compile_draft_to_ir",
    "content_hash_for_ir",
    "normalize_assignees",
    "normalize_human_approval_config",
    "normalize_join_policy",
    "serialize_canvas_draft",
    "validate_canvas_graph",
    "validate_human_approval_config",
    "validate_linear_graph",
]
