"""BFF authorization: principal from headers + permission enforcement.

MVP identity is header-based (no IdP yet):

- ``X-Flowforge-User`` — opaque actor id (optional; defaults to ``anonymous``)
- ``X-Flowforge-Roles`` — comma-separated roles: editor,publisher,operator,approver

Middleware attaches the principal to ``request.state``. Route deps call
``require_permission`` so unauthorized actions return HTTP 403 Forbidden.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Callable

from fastapi import Depends, Header, HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.rbac import Permission, Role, has_permission, parse_roles

HEADER_USER = "X-Flowforge-User"
HEADER_ROLES = "X-Flowforge-Roles"


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: str
    roles: frozenset[Role]

    def can(self, permission: Permission) -> bool:
        return has_permission(self.roles, permission)


def principal_from_headers(
    user: str | None,
    roles_raw: str | None,
) -> Principal:
    user_id = (user or "").strip() or "anonymous"
    return Principal(user_id=user_id, roles=parse_roles(roles_raw))


class AuthzMiddleware(BaseHTTPMiddleware):
    """Attach ``Principal`` to ``request.state.principal`` for every request."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request.state.principal = principal_from_headers(
            request.headers.get(HEADER_USER),
            request.headers.get(HEADER_ROLES),
        )
        return await call_next(request)


def get_principal(
    request: Request,
    x_flowforge_user: Annotated[str | None, Header()] = None,
    x_flowforge_roles: Annotated[str | None, Header()] = None,
) -> Principal:
    """FastAPI dependency — prefers middleware state, else headers."""
    principal = getattr(request.state, "principal", None)
    if isinstance(principal, Principal):
        return principal
    return principal_from_headers(x_flowforge_user, x_flowforge_roles)


def require_permission(permission: Permission) -> Callable[[Principal], Principal]:
    """Dependency factory: forbid the request when the principal lacks permission."""

    def _checker(principal: Annotated[Principal, Depends(get_principal)]) -> Principal:
        if not principal.can(permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "message": "forbidden",
                    "permission": permission.value,
                    "roles": sorted(r.value for r in principal.roles),
                },
            )
        return principal

    return _checker


RequireEditDraft = Annotated[Principal, Depends(require_permission(Permission.EDIT_DRAFT))]
RequirePublish = Annotated[Principal, Depends(require_permission(Permission.PUBLISH))]
RequireOperateRun = Annotated[
    Principal, Depends(require_permission(Permission.OPERATE_RUN))
]
RequireApprove = Annotated[Principal, Depends(require_permission(Permission.APPROVE))]
