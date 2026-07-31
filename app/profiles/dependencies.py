"""Profile module dependencies."""

from app.core.dependencies import DbSession
from app.profiles.services import ProfileService


async def get_profile_service(db: DbSession) -> ProfileService:
    return ProfileService(db)
