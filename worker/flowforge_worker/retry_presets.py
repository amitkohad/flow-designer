"""Temporal Activity RetryPolicy presets for connector Activities (G2)."""

from __future__ import annotations

from datetime import timedelta

from temporalio.common import RetryPolicy

# Named presets builders can pick on HTTP / notify nodes.
RETRY_PRESET_DEFAULT = "default"
RETRY_PRESET_AGGRESSIVE = "aggressive"
RETRY_PRESET_NONE = "none"

_PRESETS: dict[str, RetryPolicy] = {
    RETRY_PRESET_DEFAULT: RetryPolicy(
        initial_interval=timedelta(seconds=1),
        backoff_coefficient=2.0,
        maximum_interval=timedelta(seconds=30),
        maximum_attempts=3,
    ),
    RETRY_PRESET_AGGRESSIVE: RetryPolicy(
        initial_interval=timedelta(milliseconds=200),
        backoff_coefficient=2.0,
        maximum_interval=timedelta(seconds=10),
        maximum_attempts=5,
    ),
    RETRY_PRESET_NONE: RetryPolicy(maximum_attempts=1),
}


def retry_policy_for_preset(name: str | None) -> RetryPolicy:
    key = (name or RETRY_PRESET_DEFAULT).strip().lower()
    return _PRESETS.get(key, _PRESETS[RETRY_PRESET_DEFAULT])


def list_retry_presets() -> list[str]:
    return [RETRY_PRESET_DEFAULT, RETRY_PRESET_AGGRESSIVE, RETRY_PRESET_NONE]
