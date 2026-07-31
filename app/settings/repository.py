"""User settings persistence."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.settings.models import UserSettings


class SettingsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create(self, user_id: UUID) -> UserSettings:
        settings = await self.session.scalar(
            select(UserSettings).where(UserSettings.user_id == user_id)
        )
        if settings is None:
            settings = UserSettings(user_id=user_id)
            self.session.add(settings)
            await self.session.flush()
        return settings

    async def update(self, user_id: UUID, values: dict) -> UserSettings:
        settings = await self.get_or_create(user_id)
        for field, value in values.items():
            setattr(settings, field, value)
        await self.session.flush()
        return settings
