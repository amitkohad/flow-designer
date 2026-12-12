"""Flowforge IR: linear graph schema, validation, and compile (B2 / C3)."""

from flowforge_ir.compile import compile_draft_to_ir, serialize_canvas_draft
from flowforge_ir.schema import (
    CANVAS_NODE_TYPES,
    DEFAULT_JOIN_POLICY,
    DEFAULT_SPLIT_PATH_LABELS,
    IR_SCHEMA_VERSION,
    LINEAR_NODE_TYPES,
    NODE_TYPE_END,
    NODE_TYPE_HTTP,
    NODE_TYPE_HUMAN_APPROVAL,
    NODE_TYPE_MANUAL,
    NODE_TYPE_MERGE,
    NODE_TYPE_SPLIT,
    NODE_TYPE_WAIT,
)
from flowforge_ir.validate import IrValidationError, validate_linear_graph

__all__ = [
    "CANVAS_NODE_TYPES",
    "DEFAULT_JOIN_POLICY",
    "DEFAULT_SPLIT_PATH_LABELS",
    "IR_SCHEMA_VERSION",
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
    "serialize_canvas_draft",
    "validate_linear_graph",
]
