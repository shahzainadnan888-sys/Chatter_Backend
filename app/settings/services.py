"""User settings business logic."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.settings.repository import SettingsRepository
from app.settings.schemas import (
    NotificationSettingsUpdate,
    PrivacySettingsUpdate,
    SecuritySettingsUpdate,
    SettingsUpdate,
    ThemeSettingsUpdate,
)


class SettingsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = SettingsRepository(session)

    async def get(self, user_id: UUID):
        settings = await self.repo.get_or_create(user_id)
        await self.session.commit()
        return settings

    async def update(
        self,
        user_id: UUID,
        body: SettingsUpdate
        | PrivacySettingsUpdate
        | ThemeSettingsUpdate
        | NotificationSettingsUpdate
        | SecuritySettingsUpdate,
    ):
        values = body.model_dump(exclude_unset=True)
        settings = await self.repo.update(user_id, values)
        await self.session.commit()
        return settings
