"""Media business logic."""

import asyncio
from uuid import UUID

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.media.models import MediaFile, MediaKind
from app.media.repository import MediaRepository
from app.users.models import User
from app.utils.cloudinary import MediaType, cloudinary_service


class MediaService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = MediaRepository(session)

    async def upload(
        self,
        *,
        file: UploadFile,
        media_type: MediaType,
        user: User,
    ) -> MediaFile:
        if not file.filename:
            raise ValidationError("A filename is required")
        uploaded = await cloudinary_service.upload(
            file, media_type=media_type, user_id=str(user.id)
        )
        media = MediaFile(
            uploader_id=user.id,
            kind=MediaKind(media_type.value),
            **uploaded,
        )
        try:
            await self.repo.create(media)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            await asyncio.to_thread(
                cloudinary_service.delete,
                uploaded["public_id"],
                resource_type=uploaded["resource_type"],
            )
            raise
        return media

    async def get(self, *, file_id: UUID, user: User) -> MediaFile:
        media = await self.repo.get(file_id)
        if media is None:
            raise NotFoundError("Media file not found")
        if media.uploader_id != user.id:
            raise ForbiddenError("You do not have access to this media file")
        return media

    async def delete(self, *, file_id: UUID, user: User) -> None:
        media = await self.get(file_id=file_id, user=user)
        deleted = await asyncio.to_thread(
            cloudinary_service.delete,
            media.public_id,
            resource_type=media.resource_type,
        )
        if not deleted:
            raise ValidationError("Failed to delete media from storage")
        await self.repo.delete(media)
        await self.session.commit()
