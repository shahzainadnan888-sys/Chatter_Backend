"""Call module dependencies."""

from typing import Annotated

from fastapi import Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.calls.service import CallService
from app.database.redis import get_redis
from app.database.session import get_db

DbSession = Annotated[AsyncSession, Depends(get_db)]
RedisClient = Annotated[Redis, Depends(get_redis)]


async def get_call_service(db: DbSession, redis: RedisClient) -> CallService:
    return CallService(db, redis)
