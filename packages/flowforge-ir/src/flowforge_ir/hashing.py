"""Canonical content hashing for immutable published IR (Epic H / FR-001)."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_ir_bytes(ir: dict[str, Any]) -> bytes:
    """
    Deterministic UTF-8 JSON for hashing.

    Key order is sorted; separators are compact so hashes are stable across
    Python versions and process restarts.
    """
    return json.dumps(ir, sort_keys=True, separators=(",", ":")).encode("utf-8")


def content_hash_for_ir(ir: dict[str, Any]) -> str:
    """Return SHA-256 hex digest of the canonical IR payload."""
    return hashlib.sha256(canonical_ir_bytes(ir)).hexdigest()
