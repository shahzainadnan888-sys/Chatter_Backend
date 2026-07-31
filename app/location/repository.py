"""Live location persistence."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.chats.models import ChatParticipant
from app.location.models import LiveLocation


class LocationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def is_chat_participant(self, chat_id: UUID, user_id: UUID) -> bool:
        return bool(
            await self.session.scalar(
                select(ChatParticipant.id).where(
                    ChatParticipant.chat_id == chat_id,
                    ChatParticipant.user_id == user_id,
                    ChatParticipant.left_at.is_(None),
                )
            )
        )

    async def active_for_user(self, user_id: UUID) -> LiveLocation | None:
        return await self.session.scalar(
            select(LiveLocation)
            .where(
                LiveLocation.user_id == user_id,
                LiveLocation.is_active.is_(True),
                LiveLocation.expires_at > datetime.now(UTC),
            )
            .order_by(LiveLocation.last_updated_at.desc())
            .limit(1)
        )

    async def save(self, location: LiveLocation) -> LiveLocation:
        self.session.add(location)
        await self.session.flush()
        return location

    async def stop(self, user_id: UUID) -> int:
        result = await self.session.execute(
            update(LiveLocation)
            .where(LiveLocation.user_id == user_id, LiveLocation.is_active.is_(True))
            .values(is_active=False, last_updated_at=datetime.now(UTC))
        )
        return int(result.rowcount or 0)
