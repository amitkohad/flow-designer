"""HumanApproval IR config: assignees + Update name (D1 / 003)."""

from __future__ import annotations

from typing import Any

# Temporal Update name registered on FlowforgeFlow.
APPROVAL_UPDATE_NAME = "submit_approval"

DECISION_APPROVE = "approve"
DECISION_REJECT = "reject"
VALID_DECISIONS = frozenset({DECISION_APPROVE, DECISION_REJECT})


def normalize_human_approval_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    """
    Normalize HumanApproval node config for published IR.

    Assignee rules (T001):
    - at least one non-empty assignee id (user/role/email opaque string)
    - duplicates collapsed while preserving order
    - accepts assignees | assignee | assigned_to (string or list)
    """
    source = raw if isinstance(raw, dict) else {}
    assignees = normalize_assignees(source)
    config: dict[str, Any] = {"assignees": assignees}

    label = source.get("label")
    if label is not None and str(label).strip():
        config["label"] = str(label).strip()

    update_name = source.get("update_name", source.get("updateName"))
    if isinstance(update_name, str) and update_name.strip():
        config["update_name"] = update_name.strip()
    else:
        config["update_name"] = APPROVAL_UPDATE_NAME

    return config


def normalize_assignees(raw: dict[str, Any]) -> list[str]:
    """Extract ordered unique assignee ids from config aliases."""
    value = raw.get("assignees")
    if value is None:
        value = raw.get("assignee")
    if value is None:
        value = raw.get("assigned_to", raw.get("assignedTo"))

    items: list[str] = []
    if isinstance(value, str):
        if value.strip():
            items.append(value.strip())
    elif isinstance(value, list):
        for entry in value:
            if isinstance(entry, str) and entry.strip():
                items.append(entry.strip())
            elif isinstance(entry, dict):
                # Allow {id: "..."} / {user_id: "..."} shapes from designer.
                for key in ("id", "user_id", "userId", "email", "role"):
                    nested = entry.get(key)
                    if isinstance(nested, str) and nested.strip():
                        items.append(nested.strip())
                        break

    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def validate_human_approval_config(node_id: str, cfg: dict[str, Any]) -> list[str]:
    """Return actionable errors for HumanApproval config."""
    errors: list[str] = []
    assignees = cfg.get("assignees")
    if not isinstance(assignees, list) or not assignees:
        errors.append(
            f"HumanApproval node '{node_id}' requires at least one assignee "
            "(config.assignees)"
        )
    elif not all(isinstance(a, str) and a.strip() for a in assignees):
        errors.append(
            f"HumanApproval node '{node_id}' assignees must be non-empty strings"
        )

    update_name = cfg.get("update_name", APPROVAL_UPDATE_NAME)
    if not isinstance(update_name, str) or not update_name.strip():
        errors.append(
            f"HumanApproval node '{node_id}' requires a non-empty update_name"
        )
    return errors
