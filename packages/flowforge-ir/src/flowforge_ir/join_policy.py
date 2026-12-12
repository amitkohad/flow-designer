"""JoinPolicy normalization helpers (Merge node config)."""

from __future__ import annotations

from typing import Any

from flowforge_ir.schema import (
    DEFAULT_JOIN_POLICY,
    JOIN_POLICY_N_OF_M,
    JOIN_POLICY_WAIT_ALL,
    JOIN_POLICY_WAIT_ANY,
)

JOIN_MODES = frozenset(
    {
        JOIN_POLICY_WAIT_ALL,
        JOIN_POLICY_WAIT_ANY,
        JOIN_POLICY_N_OF_M,
    }
)


def normalize_join_policy(raw: Any) -> dict[str, object]:
    """Merge designer join_policy with defaults; coerce types."""
    base = dict(DEFAULT_JOIN_POLICY)
    if not isinstance(raw, dict):
        return base

    mode = raw.get("mode", base["mode"])
    if isinstance(mode, str) and mode.strip().lower() in JOIN_MODES:
        base["mode"] = mode.strip().lower()
    else:
        base["mode"] = JOIN_POLICY_WAIT_ALL

    n_of_m = raw.get("n_of_m", raw.get("nOfM", base["n_of_m"]))
    if n_of_m is None or n_of_m == "":
        base["n_of_m"] = None
    else:
        try:
            base["n_of_m"] = int(n_of_m)
        except (TypeError, ValueError):
            base["n_of_m"] = None

    base["fail_fast"] = _as_bool(
        raw.get("fail_fast", raw.get("failFast", base["fail_fast"]))
    )
    base["ignore_failures"] = _as_bool(
        raw.get(
            "ignore_failures",
            raw.get("ignoreFailures", base["ignore_failures"]),
        )
    )

    base["per_branch_timeout_seconds"] = _as_optional_positive_float(
        raw.get(
            "per_branch_timeout_seconds",
            raw.get("perBranchTimeoutSeconds", base["per_branch_timeout_seconds"]),
        )
    )
    base["overall_timeout_seconds"] = _as_optional_positive_float(
        raw.get(
            "overall_timeout_seconds",
            raw.get("overallTimeoutSeconds", base["overall_timeout_seconds"]),
        )
    )
    return base


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False


def _as_optional_positive_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    return number
