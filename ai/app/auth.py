import os
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

import jwt
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import AppError

ROLES = {"ROLE_ANALYST", "ROLE_DATA_MANAGER", "ROLE_ADMIN"}
JWT_ISSUER = "marketlens-auth"
JWT_ALGORITHM = "HS256"
DEFAULT_DEV_STUB_USER_ID = "00000000-0000-0000-0000-000000000001"
DEFAULT_DEV_STUB_EMAIL = "stub@marketlens.io"
DEFAULT_DEV_STUB_ROLE = "ROLE_ANALYST"

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthUser:
    """Authenticated identity extracted from a validated MarketLens JWT."""

    id: uuid.UUID
    email: str
    role: str


def _parse_user_uuid(raw_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(raw_id))
    except (ValueError, TypeError) as exc:
        raise AppError("UNAUTHENTICATED", "Invalid user identifier in token.", status_code=401) from exc


def _decode_jwt(token: str) -> AuthUser:
    secret = os.getenv("JWT_SECRET")
    if not secret:
        raise AppError("INTERNAL_ERROR", "JWT signing secret is not configured.", status_code=500)

    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=[JWT_ALGORITHM],
            issuer=JWT_ISSUER,
            options={"require": ["exp", "iss", "sub", "role"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError("TOKEN_EXPIRED", "Access token has expired.", status_code=401) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError("UNAUTHENTICATED", "Invalid access token.", status_code=401) from exc

    role = claims.get("role")
    if role not in ROLES:
        raise AppError("UNAUTHENTICATED", "Unknown role in token.", status_code=401)

    user_id = _parse_user_uuid(claims["sub"])
    return AuthUser(id=user_id, email=str(claims.get("email", "")), role=role)


def _resolve_dev_stub(
    x_debug_user_id: Optional[str],
    x_debug_role: str,
) -> AuthUser:
    if x_debug_role not in ROLES:
        raise AppError("UNAUTHENTICATED", "Unknown role.", status_code=401)
    raw_id = x_debug_user_id or DEFAULT_DEV_STUB_USER_ID
    return AuthUser(
        id=_parse_user_uuid(raw_id),
        email=DEFAULT_DEV_STUB_EMAIL,
        role=x_debug_role,
    )


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_debug_user_id: Optional[str] = Header(default=None, alias="X-Debug-User-Id"),
    x_debug_role: str = Header(default=DEFAULT_DEV_STUB_ROLE, alias="X-Debug-Role"),
) -> AuthUser:
    """Validate Bearer JWT (or optional local dev stub when AUTH_STUB_ENABLED=true)."""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        return _decode_jwt(credentials.credentials)

    if os.getenv("AUTH_STUB_ENABLED", "false").lower() == "true":
        return _resolve_dev_stub(x_debug_user_id, x_debug_role)

    raise AppError("UNAUTHENTICATED", "Missing bearer token.", status_code=401)


def require_roles(*allowed: str) -> Callable[..., AuthUser]:
    """Dependency factory enforcing RBAC against Member 5's role matrix."""

    def checker(user: AuthUser = Depends(get_current_user)) -> AuthUser:
        if user.role not in allowed:
            raise AppError("FORBIDDEN", "You do not have access to this resource.", status_code=403)
        return user

    return checker