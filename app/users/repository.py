"""User data access layer."""

from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.users.models import (
    Block,
    FriendRequest,
    FriendRequestStatus,
    Friendship,
    Report,
    User,
    UserStatus,
)


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: UUID) -> User | None:
        result = await self.session.execute(
            select(User).where(User.id == user_id).options(selectinload(User.profile))
        )
        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> User | None:
        result = await self.session.execute(
            select(User)
            .where(func.lower(User.username) == username.lower())
            .options(selectinload(User.profile))
        )
        return result.scalar_one_or_none()

    async def search_users(
        self,
        query: str,
        *,
        current_user_id: UUID,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[User], int]:
        pattern = f"%{query.strip()}%"
        blocked_ids = select(Block.blocked_id).where(Block.blocker_id == current_user_id)
        blocker_ids = select(Block.blocker_id).where(Block.blocked_id == current_user_id)
        filters = (
            User.status == UserStatus.ACTIVE,
            User.id != current_user_id,
            User.id.not_in(blocked_ids),
            User.id.not_in(blocker_ids),
        )

        from app.profiles.models import Profile

        filters = filters + (
            or_(
                User.username.ilike(pattern),
                select(Profile.id)
                .where(Profile.user_id == User.id, Profile.display_name.ilike(pattern))
                .exists(),
            ),
        )
        total = await self.session.scalar(select(func.count(User.id)).where(*filters))
        result = await self.session.execute(
            select(User)
            .where(*filters)
            .options(selectinload(User.profile))
            .order_by(User.username)
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all()), int(total or 0)

    async def block_user(self, blocker_id: UUID, blocked_id: UUID) -> Block:
        block = Block(blocker_id=blocker_id, blocked_id=blocked_id)
        self.session.add(block)
        await self.session.execute(
            delete(Friendship).where(
                or_(
                    and_(
                        Friendship.user_id == blocker_id,
                        Friendship.friend_id == blocked_id,
                    ),
                    and_(
                        Friendship.user_id == blocked_id,
                        Friendship.friend_id == blocker_id,
                    ),
                )
            )
        )
        await self.session.execute(
            delete(FriendRequest).where(
                FriendRequest.status == FriendRequestStatus.PENDING,
                or_(
                    and_(
                        FriendRequest.from_user_id == blocker_id,
                        FriendRequest.to_user_id == blocked_id,
                    ),
                    and_(
                        FriendRequest.from_user_id == blocked_id,
                        FriendRequest.to_user_id == blocker_id,
                    ),
                ),
            )
        )
        await self.session.flush()
        await self.session.refresh(block)
        return block

    async def unblock_user(self, blocker_id: UUID, blocked_id: UUID) -> bool:
        result = await self.session.execute(
            delete(Block).where(
                Block.blocker_id == blocker_id,
                Block.blocked_id == blocked_id,
            )
        )
        return bool(result.rowcount)

    async def list_blocked(
        self,
        blocker_id: UUID,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[User], int]:
        total = await self.session.scalar(
            select(func.count(Block.id)).where(Block.blocker_id == blocker_id)
        )
        result = await self.session.execute(
            select(User)
            .join(Block, Block.blocked_id == User.id)
            .where(Block.blocker_id == blocker_id)
            .options(selectinload(User.profile))
            .order_by(Block.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all()), int(total or 0)

    async def is_blocked(self, blocker_id: UUID, blocked_id: UUID) -> bool:
        result = await self.session.scalar(
            select(Block.id).where(
                Block.blocker_id == blocker_id,
                Block.blocked_id == blocked_id,
            )
        )
        return result is not None

    async def create_report(
        self,
        *,
        reporter_id: UUID,
        reported_user_id: UUID,
        reason: str,
        description: str | None,
    ) -> Report:
        report = Report(
            reporter_id=reporter_id,
            reported_user_id=reported_user_id,
            reason=reason,
            description=description,
        )
        self.session.add(report)
        await self.session.flush()
        await self.session.refresh(report)
        return report

    async def get_friend_request(
        self,
        from_user_id: UUID,
        to_user_id: UUID,
        *,
        for_update: bool = False,
    ) -> FriendRequest | None:
        statement = select(FriendRequest).where(
            FriendRequest.from_user_id == from_user_id,
            FriendRequest.to_user_id == to_user_id,
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def create_friend_request(
        self, from_user_id: UUID, to_user_id: UUID
    ) -> FriendRequest:
        request = await self.get_friend_request(from_user_id, to_user_id, for_update=True)
        if request is None:
            request = FriendRequest(from_user_id=from_user_id, to_user_id=to_user_id)
            self.session.add(request)
        else:
            request.status = FriendRequestStatus.PENDING
        await self.session.flush()
        await self.session.refresh(request)
        return request

    async def accept_friend_request(
        self, to_user_id: UUID, from_user_id: UUID
    ) -> FriendRequest | None:
        request = await self.get_friend_request(from_user_id, to_user_id, for_update=True)
        if request is None or request.status != FriendRequestStatus.PENDING:
            return None
        request.status = FriendRequestStatus.ACCEPTED
        self.session.add_all(
            [
                Friendship(user_id=to_user_id, friend_id=from_user_id),
                Friendship(user_id=from_user_id, friend_id=to_user_id),
            ]
        )
        await self.session.flush()
        await self.session.refresh(request)
        return request

    async def reject_friend_request(
        self, to_user_id: UUID, from_user_id: UUID
    ) -> FriendRequest | None:
        request = await self.get_friend_request(from_user_id, to_user_id, for_update=True)
        if request is None or request.status != FriendRequestStatus.PENDING:
            return None
        request.status = FriendRequestStatus.REJECTED
        await self.session.flush()
        await self.session.refresh(request)
        return request

    async def cancel_friend_request(
        self, from_user_id: UUID, to_user_id: UUID
    ) -> FriendRequest | None:
        request = await self.get_friend_request(from_user_id, to_user_id, for_update=True)
        if request is None or request.status != FriendRequestStatus.PENDING:
            return None
        request.status = FriendRequestStatus.CANCELLED
        await self.session.flush()
        await self.session.refresh(request)
        return request

    async def are_friends(self, user_id: UUID, friend_id: UUID) -> bool:
        friendship_id = await self.session.scalar(
            select(Friendship.id).where(
                Friendship.user_id == user_id,
                Friendship.friend_id == friend_id,
            )
        )
        return friendship_id is not None

    async def remove_friend(self, user_id: UUID, friend_id: UUID) -> bool:
        result = await self.session.execute(
            delete(Friendship).where(
                or_(
                    and_(
                        Friendship.user_id == user_id,
                        Friendship.friend_id == friend_id,
                    ),
                    and_(
                        Friendship.user_id == friend_id,
                        Friendship.friend_id == user_id,
                    ),
                )
            )
        )
        return bool(result.rowcount)

    async def list_friends(
        self,
        user_id: UUID,
        *,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[User], int]:
        total = await self.session.scalar(
            select(func.count(Friendship.id)).where(Friendship.user_id == user_id)
        )
        result = await self.session.execute(
            select(User)
            .join(Friendship, Friendship.friend_id == User.id)
            .where(Friendship.user_id == user_id, User.status == UserStatus.ACTIVE)
            .options(selectinload(User.profile))
            .order_by(User.username)
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all()), int(total or 0)

    async def list_friend_requests(
        self,
        user_id: UUID,
        *,
        incoming: bool = True,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[FriendRequest], int]:
        owner_filter = (
            FriendRequest.to_user_id == user_id
            if incoming
            else FriendRequest.from_user_id == user_id
        )
        filters = (owner_filter, FriendRequest.status == FriendRequestStatus.PENDING)
        total = await self.session.scalar(select(func.count(FriendRequest.id)).where(*filters))
        result = await self.session.execute(
            select(FriendRequest)
            .where(*filters)
            .order_by(FriendRequest.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all()), int(total or 0)

    async def update_username(self, user: User, username: str) -> User:
        user.username = username
        await self.session.flush()
        await self.session.refresh(user)
        return user
