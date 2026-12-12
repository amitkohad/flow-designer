"""IR schema constants for B2 linear nodes (Manual / HTTP / Wait / End)."""

from __future__ import annotations

IR_SCHEMA_VERSION = "flowforge.ir.v0"

NODE_TYPE_MANUAL = "Manual"
NODE_TYPE_HTTP = "HTTP"
NODE_TYPE_WAIT = "Wait"
NODE_TYPE_END = "End"

LINEAR_NODE_TYPES = frozenset(
    {
        NODE_TYPE_MANUAL,
        NODE_TYPE_HTTP,
        NODE_TYPE_WAIT,
        NODE_TYPE_END,
    }
)

# Accept common designer aliases when compiling drafts.
NODE_TYPE_ALIASES: dict[str, str] = {
    "manual": NODE_TYPE_MANUAL,
    "manualstart": NODE_TYPE_MANUAL,
    "manual_start": NODE_TYPE_MANUAL,
    "start": NODE_TYPE_MANUAL,
    "http": NODE_TYPE_HTTP,
    "httprequest": NODE_TYPE_HTTP,
    "wait": NODE_TYPE_WAIT,
    "delay": NODE_TYPE_WAIT,
    "end": NODE_TYPE_END,
}
