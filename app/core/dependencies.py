"""Shared FastAPI dependencies: auth, DB, Redis."""

from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.database.redis import get_redis
from app.database.session import get_db
from app.users.models import User, UserRole, UserStatus

security_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    request: Request,
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security_scheme)] = None,
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication required")

    token = credentials.credentials
    try:
        payload = decode_token(token)
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid access token") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Invalid token type")

    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError("Invalid token payload")

    # Check Redis blacklist
    try:
        redis = get_redis()
        jti = payload.get("jti")
        if jti and await redis.exists(f"token:blacklist:{jti}"):
            raise UnauthorizedError("Token has been revoked")
    except UnauthorizedError:
        raise
    except Exception:
        pass

    result = await db.execute(
        select(User)
        .where(User.id == UUID(user_id))
        .options(selectinload(User.profile), selectinload(User.settings))
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise UnauthorizedError("User not found")
    if user.status == UserStatus.SUSPENDED:
        raise ForbiddenError("Account is suspended")
    if user.status == UserStatus.DELETED:
        raise UnauthorizedError("Account has been deleted")
    if user.status == UserStatus.PENDING:
        raise ForbiddenError("Email verification required")

    request.state.user = user
    return user


async def get_current_active_user(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    if not user.is_email_verified or user.status != UserStatus.ACTIVE:
        raise ForbiddenError("Account is not active")
    return user


async def get_optional_user(
    request: Request,
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security_scheme)] = None,
) -> User | None:
    if credentials is None:
        return None
    try:
        return await get_current_user(request, db, credentials)
    except (UnauthorizedError, ForbiddenError):
        return None


def require_roles(*roles: UserRole):
    async def _checker(user: Annotated[User, Depends(get_current_active_user)]) -> User:
        if user.role not in roles and user.role != UserRole.SUPERADMIN:
            raise ForbiddenError("Insufficient permissions")
        return user

    return _checker


CurrentUser = Annotated[User, Depends(get_current_active_user)]
OptionalUser = Annotated[User | None, Depends(get_optional_user)]
AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.SUPERADMIN))]
