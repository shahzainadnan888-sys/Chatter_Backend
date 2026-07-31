"""User module dependencies."""

from app.core.dependencies import DbSession
from app.users.services import UserService


async def get_user_service(db: DbSession) -> UserService:
    return UserService(db)
