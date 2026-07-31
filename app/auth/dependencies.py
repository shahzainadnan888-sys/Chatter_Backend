"""Auth module dependencies."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.services import AuthService
from app.database.session import get_db


async def get_auth_service(db: AsyncSession = Depends(get_db)) -> AuthService:
    return AuthService(db)
