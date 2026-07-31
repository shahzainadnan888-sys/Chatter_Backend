"""Redis-backed presence with database fallback."""

import json
from datetime import UTC, datetime
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import NotFoundError, ServiceUnavailableError
from app.users.models import User


class PresenceService:
    def __init__(self, session: AsyncSession, redis: Redis) -> None:
        self.session = session
        self.redis = redis

    async def online(self, user: User, ttl_seconds: int) -> dict:
        now = datetime.now(UTC)
        payload = {"user_id": str(user.id), "online_since": now.isoformat()}
        try:
            await self.redis.setex(f"presence:{user.id}", ttl_seconds, json.dumps(payload))
        except Exception as exc:
            raise ServiceUnavailableError("Presence store is unavailable") from exc
        user.is_online = True
        await self.session.commit()
        return {"user_id": user.id, "is_online": True, "last_seen_at": user.last_seen_at}

    async def offline(self, user: User) -> dict:
        now = datetime.now(UTC)
        try:
            await self.redis.delete(f"presence:{user.id}")
        except Exception as exc:
            raise ServiceUnavailableError("Presence store is unavailable") from exc
        user.is_online = False
        user.last_seen_at = now
        await self.session.commit()
        return {"user_id": user.id, "is_online": False, "last_seen_at": now}

    async def status(self, target_id: UUID, requester_id: UUID) -> dict:
        result = await self.session.execute(
            select(User).where(User.id == target_id).options(selectinload(User.settings))
        )
        target = result.scalar_one_or_none()
        if target is None:
            raise NotFoundError("User not found")
        is_self = target_id == requester_id
        if not is_self and target.settings and not target.settings.show_online_status:
            return {"user_id": target_id, "is_online": False, "hidden": True}
        try:
            online = bool(await self.redis.exists(f"presence:{target_id}"))
        except (RedisError, RuntimeError):
            online = target.is_online
        last_seen = target.last_seen_at
        if not is_self and target.settings and not target.settings.show_last_seen:
            last_seen = None
        return {"user_id": target_id, "is_online": online, "last_seen_at": last_seen}
