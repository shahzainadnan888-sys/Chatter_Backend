"""Settings dependencies."""

from app.core.dependencies import DbSession
from app.settings.services import SettingsService


async def get_settings_service(db: DbSession) -> SettingsService:
    return SettingsService(db)
