"""Product RBAC v0 — org/project roles (separate from Temporal Cloud RBAC).

Roles: editor, publisher, operator, approver.
Enforced in the BFF plane (constitution VI / capability #7).
"""

from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    EDITOR = "editor"
    PUBLISHER = "publisher"
    OPERATOR = "operator"
    APPROVER = "approver"


class Permission(str, Enum):
    EDIT_DRAFT = "edit_draft"
    PUBLISH = "publish"
    OPERATE_RUN = "operate_run"
    APPROVE = "approve"


# MVP matrix: each role grants exactly the capabilities named in the spec.
ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.EDITOR: frozenset({Permission.EDIT_DRAFT}),
    Role.PUBLISHER: frozenset({Permission.PUBLISH}),
    Role.OPERATOR: frozenset({Permission.OPERATE_RUN}),
    Role.APPROVER: frozenset({Permission.APPROVE}),
}


def permissions_for_roles(roles: frozenset[Role] | set[Role]) -> frozenset[Permission]:
    granted: set[Permission] = set()
    for role in roles:
        granted |= ROLE_PERMISSIONS[role]
    return frozenset(granted)


def has_permission(roles: frozenset[Role] | set[Role], permission: Permission) -> bool:
    return permission in permissions_for_roles(roles)


def parse_roles(raw: str | None) -> frozenset[Role]:
    """Parse comma-separated role names. Unknown tokens are ignored."""
    if not raw or not raw.strip():
        return frozenset()
    found: set[Role] = set()
    for part in raw.split(","):
        token = part.strip().lower()
        if not token:
            continue
        try:
            found.add(Role(token))
        except ValueError:
            continue
    return frozenset(found)
