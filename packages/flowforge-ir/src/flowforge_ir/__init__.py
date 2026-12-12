"""Flowforge IR: linear + Split/Merge schema, validation, and compile."""

from flowforge_ir.compile import compile_draft_to_ir, serialize_canvas_draft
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
    "CANVAS_NODE_TYPES",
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
    "IrValidationError",
    "compile_draft_to_ir",
    "normalize_join_policy",
    "serialize_canvas_draft",
    "validate_canvas_graph",
    "validate_linear_graph",
]
