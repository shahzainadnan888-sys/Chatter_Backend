"""Media module dependencies."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.media.services import MediaService


async def get_media_service(db: AsyncSession = Depends(get_db)) -> MediaService:
    return MediaService(db)
