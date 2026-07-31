"""JWT authentication for WebSocket connections."""

from uuid import UUID

import jwt
from fastapi import WebSocket
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.security import decode_token
from app.database.redis import get_redis
from app.users.models import User, UserStatus

logger = get_logger(__name__)


async def authenticate_websocket(websocket: WebSocket, session: AsyncSession) -> User | None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4401, reason="Authentication token required")
        return None
    try:
        payload = decode_token(token)
        if payload.get("type") != "access" or not payload.get("sub"):
            raise jwt.InvalidTokenError("Invalid token")
        user_id = UUID(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        await websocket.close(code=4401, reason="Invalid or expired token")
        return None
    try:
        jti = payload.get("jti")
        if jti and await get_redis().exists(f"token:blacklist:{jti}"):
            await websocket.close(code=4401, reason="Token has been revoked")
            return None
    except (RedisError, RuntimeError) as exc:
        logger.warning("websocket_blacklist_check_failed", error=str(exc))
    user = await session.scalar(select(User).where(User.id == user_id))
    if user is None or user.status != UserStatus.ACTIVE or not user.is_email_verified:
        await websocket.close(code=4403, reason="Account is not active")
        return None
    return user
