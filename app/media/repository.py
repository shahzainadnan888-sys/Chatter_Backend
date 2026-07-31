"""Media data access layer."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.media.models import MediaFile


class MediaRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, media: MediaFile) -> MediaFile:
        self.session.add(media)
        await self.session.flush()
        await self.session.refresh(media)
        return media

    async def get(self, file_id: UUID) -> MediaFile | None:
        result = await self.session.execute(select(MediaFile).where(MediaFile.id == file_id))
        return result.scalar_one_or_none()

    async def delete(self, media: MediaFile) -> None:
        await self.session.delete(media)
        await self.session.flush()
