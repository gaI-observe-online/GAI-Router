"""P1 Router — Authentication & Authorization.

JWT RS256 validation with Keycloak integration.
RBAC scope-based access control.
"""
from __future__ import annotations

from typing import Optional, List

import structlog
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError
from pydantic import BaseModel, Field

from p1_router.core.config import get_settings

logger = structlog.get_logger()
security = HTTPBearer(auto_error=False)


class TokenPayload(BaseModel):
    """JWT token payload."""

    sub: str = Field(..., description="Subject (user ID)")
    email: Optional[str] = Field(default=None, description="User email")
    roles: List[str] = Field(default_factory=list, description="User roles")
    scope: str = Field(default="", description="OAuth2 scope")
    exp: Optional[int] = Field(default=None, description="Expiration timestamp")
    iss: Optional[str] = Field(default=None, description="Issuer")
    aud: Optional[str] = Field(default=None, description="Audience")


class User(BaseModel):
    """Authenticated user model."""

    user_id: str = Field(..., description="User identifier")
    email: Optional[str] = Field(default=None, description="User email")
    roles: List[str] = Field(default_factory=list, description="User roles")
    scopes: List[str] = Field(default_factory=list, description="Granted scopes")
    is_authenticated: bool = Field(default=True, description="Authentication status")


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> User:
    """Validate JWT token and return authenticated user.

    Args:
        credentials: HTTP Bearer token credentials.

    Returns:
        Authenticated user with roles and scopes.

    Raises:
        HTTPException: If authentication fails or token is invalid.
    """
    settings = get_settings()

    if not settings.require_auth:
        # Development mode: return anonymous user with all scopes
        return User(
            user_id="anonymous",
            email="dev@gai-observe.local",
            roles=["admin"],
            scopes=["read", "write", "admin", "route", "audit"],
            is_authenticated=True,
        )

    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            key=settings.jwt_public_key,
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
        token_payload = TokenPayload(**payload)
    except JWTError as exc:
        logger.warning("auth.jwt_error", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Parse scopes from space-separated string
    scopes = token_payload.scope.split() if token_payload.scope else []

    return User(
        user_id=token_payload.sub,
        email=token_payload.email,
        roles=token_payload.roles,
        scopes=scopes,
        is_authenticated=True,
    )


def require_scope(required_scope: str):
    """Dependency factory that requires a specific OAuth2 scope.

    Usage:
        @router.post("/route")
        async def route_request(
            user: User = Depends(require_scope("route")),
        ):
            ...

    Args:
        required_scope: Required OAuth2 scope.

    Returns:
        Dependency function that validates scope.
    """
    async def _check_scope(user: User = Depends(get_current_user)) -> User:
        if "admin" in user.scopes or required_scope in user.scopes:
            return user
        logger.warning(
            "auth.scope_denied",
            user_id=user.user_id,
            required=required_scope,
            granted=user.scopes,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient scope. Required: {required_scope}",
        )
    return _check_scope


def require_role(required_role: str):
    """Dependency factory that requires a specific role.

    Usage:
        @router.post("/admin")
        async def admin_action(
            user: User = Depends(require_role("admin")),
        ):
            ...

    Args:
        required_role: Required role.

    Returns:
        Dependency function that validates role.
    """
    async def _check_role(user: User = Depends(get_current_user)) -> User:
        if required_role in user.roles:
            return user
        logger.warning(
            "auth.role_denied",
            user_id=user.user_id,
            required=required_role,
            granted=user.roles,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient role. Required: {required_role}",
        )
    return _check_role
