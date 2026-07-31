"""User business logic."""

from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.notifications.models import NotificationType
from app.notifications.services import NotificationService
from app.users.models import FriendRequest, FriendRequestStatus, User, UserStatus
from app.users.repository import UserRepository
from app.utils.schemas import paginated
from app.utils.username import normalize_username, validate_username


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = UserRepository(session)
        self.notifications = NotificationService(session)

    @staticmethod
    def _actor_data(user: User) -> dict[str, Any]:
        profile = user.profile
        return {
            "actor_username": user.username,
            "actor_display_name": profile.display_name if profile else None,
            "actor_avatar_url": profile.avatar_url if profile else None,
        }

    @staticmethod
    def _display_name(user: User) -> str:
        profile = user.profile
        return (profile.display_name if profile else None) or user.username

    @staticmethod
    def _public_user(user: User) -> dict[str, Any]:
        profile = user.profile
        return {
            "id": user.id,
            "username": user.username,
            "display_name": profile.display_name if profile else None,
            "bio": profile.bio if profile else None,
            "avatar_url": profile.avatar_url if profile else None,
            "is_online": user.is_online,
            "last_seen_at": user.last_seen_at,
            "created_at": user.created_at,
        }

    @classmethod
    def _detail_user(cls, user: User) -> dict[str, Any]:
        return {
            **cls._public_user(user),
            "email": user.email,
            "role": user.role.value,
            "status": user.status.value,
            "is_email_verified": user.is_email_verified,
            "updated_at": user.updated_at,
        }

    async def get_me(self, current_user: User) -> dict[str, Any]:
        return self._detail_user(current_user)

    async def get_user(self, username: str, current_user: User) -> dict[str, Any]:
        normalized = normalize_username(username)
        user = await self.repo.get_by_username(normalized)
        if user is None or user.status != UserStatus.ACTIVE:
            raise NotFoundError("User not found")
        if user.id != current_user.id and (
            await self.repo.is_blocked(current_user.id, user.id)
            or await self.repo.is_blocked(user.id, current_user.id)
        ):
            raise ForbiddenError("This user is not available")
        return self._public_user(user)

    async def search_users(
        self,
        query: str,
        current_user: User,
        *,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        query = query.strip()
        if len(query) < 2:
            raise ValidationError("Search query must contain at least 2 characters")
        users, total = await self.repo.search_users(
            query,
            current_user_id=current_user.id,
            offset=(page - 1) * page_size,
            limit=page_size,
        )
        return paginated(
            [self._public_user(user) for user in users],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def update_username(self, current_user: User, username: str) -> dict[str, Any]:
        normalized = validate_username(username)
        if normalized == current_user.username:
            return self._detail_user(current_user)
        existing = await self.repo.get_by_username(normalized)
        if existing is not None and existing.id != current_user.id:
            raise ConflictError("Username is already taken")
        try:
            user = await self.repo.update_username(current_user, normalized)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("Username is already taken") from exc
        return self._detail_user(user)

    async def block_user(self, current_user: User, user_id: UUID) -> None:
        if user_id == current_user.id:
            raise ValidationError("You cannot block yourself")
        if await self.repo.get_by_id(user_id) is None:
            raise NotFoundError("User not found")
        if await self.repo.is_blocked(current_user.id, user_id):
            raise ConflictError("User is already blocked")
        try:
            await self.repo.block_user(current_user.id, user_id)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("User is already blocked") from exc

    async def unblock_user(self, current_user: User, user_id: UUID) -> None:
        if not await self.repo.unblock_user(current_user.id, user_id):
            raise NotFoundError("Block not found")
        await self.session.commit()

    async def list_blocked(
        self,
        current_user: User,
        *,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        users, total = await self.repo.list_blocked(
            current_user.id,
            offset=(page - 1) * page_size,
            limit=page_size,
        )
        return paginated(
            [self._public_user(user) for user in users],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def report_user(
        self,
        current_user: User,
        *,
        user_id: UUID,
        reason: str,
        description: str | None,
    ) -> None:
        if user_id == current_user.id:
            raise ValidationError("You cannot report yourself")
        if await self.repo.get_by_id(user_id) is None:
            raise NotFoundError("User not found")
        await self.repo.create_report(
            reporter_id=current_user.id,
            reported_user_id=user_id,
            reason=reason,
            description=description,
        )
        await self.session.commit()

    async def create_friend_request(
        self, current_user: User, user_id: UUID
    ) -> FriendRequest:
        if user_id == current_user.id:
            raise ValidationError("You cannot send a friend request to yourself")
        target = await self.repo.get_by_id(user_id)
        if target is None or target.status != UserStatus.ACTIVE:
            raise NotFoundError("User not found")
        if (
            await self.repo.is_blocked(current_user.id, user_id)
            or await self.repo.is_blocked(user_id, current_user.id)
        ):
            raise ForbiddenError("Friend requests are not allowed between these users")
        if await self.repo.are_friends(current_user.id, user_id):
            raise ConflictError("You are already friends")

        existing = await self.repo.get_friend_request(current_user.id, user_id)
        if existing is not None and existing.status == FriendRequestStatus.PENDING:
            raise ConflictError("Friend request already sent")
        reverse = await self.repo.get_friend_request(user_id, current_user.id)
        if reverse is not None and reverse.status == FriendRequestStatus.PENDING:
            raise ConflictError("This user has already sent you a friend request")

        try:
            request = await self.repo.create_friend_request(current_user.id, user_id)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("Friend request already exists") from exc
        await self.notifications.notify(
            user_id,
            type=NotificationType.FRIEND_REQUEST,
            title=f"{self._display_name(current_user)} sent you a friend request",
            actor_id=current_user.id,
            data={"request_id": str(request.id), **self._actor_data(current_user)},
        )
        return request

    async def accept_friend_request(
        self, current_user: User, from_user_id: UUID
    ) -> FriendRequest:
        if await self.repo.are_friends(current_user.id, from_user_id):
            raise ConflictError("You are already friends")
        try:
            request = await self.repo.accept_friend_request(current_user.id, from_user_id)
            if request is None:
                raise NotFoundError("Pending friend request not found")
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError("Friendship already exists") from exc
        await self.notifications.notify(
            from_user_id,
            type=NotificationType.FRIEND_ACCEPTED,
            title=f"{self._display_name(current_user)} accepted your friend request",
            actor_id=current_user.id,
            data={"request_id": str(request.id), **self._actor_data(current_user)},
        )
        return request

    async def reject_friend_request(
        self, current_user: User, from_user_id: UUID
    ) -> FriendRequest:
        request = await self.repo.reject_friend_request(current_user.id, from_user_id)
        if request is None:
            raise NotFoundError("Pending friend request not found")
        await self.session.commit()
        await self.notifications.notify(
            from_user_id,
            type=NotificationType.SYSTEM,
            title=f"{self._display_name(current_user)} declined your friend request",
            actor_id=current_user.id,
            data={"request_id": str(request.id), **self._actor_data(current_user)},
        )
        return request

    async def cancel_friend_request(
        self, current_user: User, to_user_id: UUID
    ) -> FriendRequest:
        request = await self.repo.cancel_friend_request(current_user.id, to_user_id)
        if request is None:
            raise NotFoundError("Pending friend request not found")
        await self.session.commit()
        return request

    async def remove_friend(self, current_user: User, friend_id: UUID) -> None:
        if not await self.repo.remove_friend(current_user.id, friend_id):
            raise NotFoundError("Friendship not found")
        await self.session.commit()
        await self.notifications.notify(
            friend_id,
            type=NotificationType.SYSTEM,
            title=f"{self._display_name(current_user)} removed you as a friend",
            actor_id=current_user.id,
            data=self._actor_data(current_user),
        )

    async def list_friends(
        self,
        current_user: User,
        *,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        users, total = await self.repo.list_friends(
            current_user.id,
            offset=(page - 1) * page_size,
            limit=page_size,
        )
        return paginated(
            [self._public_user(user) for user in users],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def list_friend_requests(
        self,
        current_user: User,
        *,
        incoming: bool,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        requests, total = await self.repo.list_friend_requests(
            current_user.id,
            incoming=incoming,
            offset=(page - 1) * page_size,
            limit=page_size,
        )
        return paginated(requests, total=total, page=page, page_size=page_size)
