"""Tenant resolution middleware and dependencies.

This module provides request-scoped tenant resolution from either:
1. JWT token (for authenticated user requests)
2. X-Tenant-ID header (for service-to-service or admin requests)

The tenant_id is stored in request.state for easy access throughout the request lifecycle.
"""

from typing import Annotated, Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.security import get_current_user, get_tenant_id_from_header
from app.db.session import get_session
from app.models.tenant import Tenant


async def resolve_tenant_id(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:
    """Resolve tenant_id from request.

    Priority:
    1. JWT token (Authorization header)
    2. X-Tenant-ID header
    """
    # Try JWT first
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        try:
            from app.core.security import decode_token

            token = auth_header.split(" ")[1]
            token_data = decode_token(token, settings)
            return token_data.tenant_id
        except HTTPException:
            pass  # Fall through to header

    # Fall back to header
    return get_tenant_id_from_header(request, settings)


async def get_current_tenant(
    tenant_id: Annotated[str, Depends(resolve_tenant_id)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Tenant:
    """Get the current tenant from the resolved tenant_id."""
    result = await session.execute(select(Tenant).where(Tenant.id == tenant_id))
    tenant = result.scalar_one_or_none()

    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found",
        )

    if tenant.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant is not active",
        )

    return tenant


def get_tenant_id(request: Request) -> str:
    """Get tenant_id from request.state (set by middleware).

    This is a convenience function for use in route handlers after
    the tenant resolution middleware has run.
    """
    if not hasattr(request.state, "tenant_id"):
        raise RuntimeError("Tenant not resolved. Ensure tenant middleware is installed.")
    return request.state.tenant_id


class TenantMiddleware:
    """Middleware to resolve and attach tenant to request.state."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Create a request object to extract headers
        from starlette.requests import Request

        request = Request(scope, receive)

        # Resolve tenant_id
        try:
            from app.core.config import get_settings

            settings = get_settings()
            tenant_id = await resolve_tenant_id(request, settings)
            scope["state"] = scope.get("state", {})
            scope["state"]["tenant_id"] = tenant_id
        except HTTPException:
            # Let the route handler deal with auth errors
            pass

        await self.app(scope, receive, send)