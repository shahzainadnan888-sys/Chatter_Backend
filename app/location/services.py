"""Live location business logic."""

import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationError,
)
from app.location.models import LiveLocation
from app.location.repository import LocationRepository
from app.location.schemas import ShareLiveLocationRequest


class LocationService:
    def __init__(self, session: AsyncSession, redis: Redis) -> None:
        self.session = session
        self.redis = redis
        self.repo = LocationRepository(session)

    async def share(self, user_id: UUID, body: ShareLiveLocationRequest) -> LiveLocation:
        if body.duration_minutes > settings.live_location_max_duration_minutes:
            raise ValidationError(
                f"Location duration cannot exceed {settings.live_location_max_duration_minutes} minutes"
            )
        if body.chat_id and not await self.repo.is_chat_participant(body.chat_id, user_id):
            raise ForbiddenError("You are not a participant in this chat")
        now = datetime.now(UTC)
        await self.repo.stop(user_id)
        location = await self.repo.save(
            LiveLocation(
                user_id=user_id,
                chat_id=body.chat_id,
                latitude=body.latitude,
                longitude=body.longitude,
                accuracy=body.accuracy,
                heading=body.heading,
                speed=body.speed,
                is_active=True,
                started_at=now,
                expires_at=now + timedelta(minutes=body.duration_minutes),
                last_updated_at=now,
            )
        )
        payload = {
            "id": str(location.id),
            "user_id": str(user_id),
            "chat_id": str(body.chat_id) if body.chat_id else None,
            "latitude": body.latitude,
            "longitude": body.longitude,
            "accuracy": body.accuracy,
            "heading": body.heading,
            "speed": body.speed,
            "started_at": now.isoformat(),
            "expires_at": location.expires_at.isoformat(),
            "last_updated_at": now.isoformat(),
        }
        try:
            await self.redis.setex(
                f"live_location:{user_id}", body.duration_minutes * 60, json.dumps(payload)
            )
        except Exception as exc:
            await self.session.rollback()
            raise ServiceUnavailableError("Location store is unavailable") from exc
        await self.session.commit()
        return location

    async def stop(self, user_id: UUID) -> int:
        count = await self.repo.stop(user_id)
        try:
            await self.redis.delete(f"live_location:{user_id}")
        except Exception as exc:
            await self.session.rollback()
            raise ServiceUnavailableError("Location store is unavailable") from exc
        await self.session.commit()
        return count

    async def get(self, target_id: UUID, requester_id: UUID) -> LiveLocation:
        location = await self.repo.active_for_user(target_id)
        if location is None:
            raise NotFoundError("No active live location")
        if target_id != requester_id and (
            location.chat_id is None
            or not await self.repo.is_chat_participant(location.chat_id, requester_id)
        ):
            raise ForbiddenError("You cannot view this live location")
        return location
