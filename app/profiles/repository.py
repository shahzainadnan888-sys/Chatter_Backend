"""Profile data access layer."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.profiles.models import Profile
from app.users.models import User, UserStatus


class ProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_user_id(self, user_id: UUID) -> Profile | None:
        result = await self.session.execute(
            select(Profile).where(Profile.user_id == user_id).options(selectinload(Profile.user))
        )
        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> Profile | None:
        result = await self.session.execute(
            select(Profile)
            .join(User, User.id == Profile.user_id)
            .where(
                func.lower(User.username) == username.lower(),
                User.status == UserStatus.ACTIVE,
            )
            .options(selectinload(Profile.user))
        )
        return result.scalar_one_or_none()

    async def create_for_user(self, user: User) -> Profile:
        profile = Profile(user_id=user.id, display_name=user.username)
        self.session.add(profile)
        await self.session.flush()
        await self.session.refresh(profile, attribute_names=["user"])
        return profile

    async def update(self, profile: Profile, values: dict[str, Any]) -> Profile:
        for field, value in values.items():
            setattr(profile, field, value)
        await self.session.flush()
        await self.session.refresh(profile, attribute_names=["user"])
        return profile

    async def update_avatar(
        self,
        profile: Profile,
        *,
        avatar_url: str | None,
        avatar_public_id: str | None,
    ) -> Profile:
        profile.avatar_url = avatar_url
        profile.avatar_public_id = avatar_public_id
        await self.session.flush()
        await self.session.refresh(profile, attribute_names=["user"])
        return profile
