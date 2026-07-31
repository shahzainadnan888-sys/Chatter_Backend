"""Profile business logic."""

import asyncio
from typing import Any

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError
from app.profiles.models import Profile
from app.profiles.repository import ProfileRepository
from app.profiles.schemas import ProfileUpdateRequest
from app.users.models import User
from app.users.repository import UserRepository
from app.utils.cloudinary import MediaType, cloudinary_service
from app.utils.username import normalize_username


class ProfileService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ProfileRepository(session)
        self.user_repo = UserRepository(session)

    @staticmethod
    def _public_profile(profile: Profile) -> dict[str, Any]:
        return {
            "id": profile.id,
            "user_id": profile.user_id,
            "username": profile.user.username,
            "display_name": profile.display_name,
            "bio": profile.bio,
            "avatar_url": profile.avatar_url,
            "cover_url": profile.cover_url,
            "status_message": profile.status_message,
            "created_at": profile.created_at,
            "updated_at": profile.updated_at,
        }

    @classmethod
    def _detail_profile(cls, profile: Profile) -> dict[str, Any]:
        return {**cls._public_profile(profile), "phone": profile.phone}

    async def _get_or_create(self, current_user: User) -> Profile:
        profile = await self.repo.get_by_user_id(current_user.id)
        if profile is not None:
            return profile
        profile = await self.repo.create_for_user(current_user)
        await self.session.commit()
        return profile

    async def get_me(self, current_user: User) -> dict[str, Any]:
        return self._detail_profile(await self._get_or_create(current_user))

    async def get_profile(self, username: str, current_user: User) -> dict[str, Any]:
        profile = await self.repo.get_by_username(normalize_username(username))
        if profile is None:
            raise NotFoundError("Profile not found")
        if profile.user_id != current_user.id and (
            await self.user_repo.is_blocked(current_user.id, profile.user_id)
            or await self.user_repo.is_blocked(profile.user_id, current_user.id)
        ):
            raise ForbiddenError("This profile is not available")
        return self._public_profile(profile)

    async def update_profile(
        self,
        current_user: User,
        body: ProfileUpdateRequest,
    ) -> dict[str, Any]:
        profile = await self._get_or_create(current_user)
        values = body.model_dump(exclude_unset=True)
        if values:
            profile = await self.repo.update(profile, values)
            await self.session.commit()
            # Server-generated updated_at is expired after UPDATE. Refresh it
            # inside the async context before synchronous response serialization.
            await self.session.refresh(profile, attribute_names=["updated_at", "user"])
        return self._detail_profile(profile)

    async def upload_avatar(
        self,
        current_user: User,
        file: UploadFile,
    ) -> dict[str, Any]:
        profile = await self._get_or_create(current_user)
        old_public_id = profile.avatar_public_id
        uploaded = await cloudinary_service.upload(
            file,
            media_type=MediaType.PROFILE,
            user_id=str(current_user.id),
        )
        try:
            profile = await self.repo.update_avatar(
                profile,
                avatar_url=uploaded["url"],
                avatar_public_id=uploaded["public_id"],
            )
            await self.session.commit()
            await self.session.refresh(profile, attribute_names=["updated_at", "user"])
        except Exception:
            await self.session.rollback()
            await asyncio.to_thread(
                cloudinary_service.delete,
                uploaded["public_id"],
                resource_type="image",
            )
            raise

        if old_public_id:
            await asyncio.to_thread(
                cloudinary_service.delete,
                old_public_id,
                resource_type="image",
            )
        return self._detail_profile(profile)

    async def delete_avatar(self, current_user: User) -> dict[str, Any]:
        profile = await self._get_or_create(current_user)
        old_public_id = profile.avatar_public_id
        if old_public_id is None:
            return self._detail_profile(profile)

        profile = await self.repo.update_avatar(
            profile,
            avatar_url=None,
            avatar_public_id=None,
        )
        await self.session.commit()
        await self.session.refresh(profile, attribute_names=["updated_at", "user"])
        await asyncio.to_thread(
            cloudinary_service.delete,
            old_public_id,
            resource_type="image",
        )
        return self._detail_profile(profile)
