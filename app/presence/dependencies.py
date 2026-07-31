"""Presence dependencies."""

from app.core.dependencies import DbSession
from app.database.redis import get_redis
from app.presence.services import PresenceService


async def get_presence_service(db: DbSession) -> PresenceService:
    return PresenceService(db, get_redis())
