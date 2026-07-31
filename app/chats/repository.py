"""Chat data access layer."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.chats.models import Chat, ChatParticipant, ChatType
from app.profiles.models import Profile
from app.users.models import User


class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_direct_pair(self, first_user_id: UUID, second_user_id: UUID) -> None:
        """Serialize DM creation for a user pair for the current transaction."""
        pair_key = ":".join(sorted((str(first_user_id), str(second_user_id))))
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:pair_key, 0))"),
            {"pair_key": pair_key},
        )

    async def get_user_by_username(self, username: str) -> User | None:
        result = await self.session.execute(
            select(User)
            .where(func.lower(User.username) == username.lower())
            .options(selectinload(User.profile))
        )
        return result.scalar_one_or_none()

    async def find_direct_chat(
        self,
        first_user_id: UUID,
        second_user_id: UUID,
    ) -> Chat | None:
        pair = (first_user_id, second_user_id)
        direct_chat_ids = (
            select(ChatParticipant.chat_id)
            .group_by(ChatParticipant.chat_id)
            .having(
                func.count(ChatParticipant.id) == 2,
                func.count(ChatParticipant.id).filter(ChatParticipant.user_id.in_(pair)) == 2,
            )
            .subquery()
        )
        result = await self.session.execute(
            select(Chat)
            .where(
                Chat.id.in_(select(direct_chat_ids.c.chat_id)),
                Chat.type == ChatType.DIRECT,
            )
            .options(
                selectinload(Chat.participants)
                .selectinload(ChatParticipant.user)
                .selectinload(User.profile)
            )
        )
        return result.scalars().first()

    async def create_direct_chat(
        self,
        first_user_id: UUID,
        second_user_id: UUID,
        *,
        title: str | None,
        joined_at: datetime,
    ) -> Chat:
        chat = Chat(type=ChatType.DIRECT, title=title)
        chat.participants = [
            ChatParticipant(user_id=first_user_id, joined_at=joined_at),
            ChatParticipant(user_id=second_user_id, joined_at=joined_at),
        ]
        self.session.add(chat)
        await self.session.flush()
        return chat

    async def get_chat(self, chat_id: UUID) -> Chat | None:
        result = await self.session.execute(
            select(Chat)
            .where(Chat.id == chat_id)
            .options(
                selectinload(Chat.participants)
                .selectinload(ChatParticipant.user)
                .selectinload(User.profile)
            )
        )
        return result.scalar_one_or_none()

    async def get_participant(
        self,
        chat_id: UUID,
        user_id: UUID,
        *,
        for_update: bool = False,
    ) -> ChatParticipant | None:
        statement = select(ChatParticipant).where(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.user_id == user_id,
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_chats(
        self,
        user_id: UUID,
        *,
        page: int,
        page_size: int,
        archived: bool,
    ) -> tuple[list[Chat], int]:
        membership_filter = (
            ChatParticipant.user_id == user_id,
            ChatParticipant.left_at.is_(None),
            ChatParticipant.is_archived.is_(archived),
            Chat.is_active.is_(True),
        )
        total = await self.session.scalar(
            select(func.count())
            .select_from(ChatParticipant)
            .join(Chat, Chat.id == ChatParticipant.chat_id)
            .where(*membership_filter)
        )
        result = await self.session.execute(
            select(Chat)
            .join(ChatParticipant, ChatParticipant.chat_id == Chat.id)
            .where(*membership_filter)
            .order_by(
                ChatParticipant.is_favorite.desc(),
                Chat.last_message_at.desc().nullslast(),
                Chat.created_at.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(
                selectinload(Chat.participants)
                .selectinload(ChatParticipant.user)
                .selectinload(User.profile)
            )
        )
        return list(result.scalars().all()), int(total or 0)

    async def refresh_chat(self, chat: Chat) -> Chat:
        await self.session.refresh(chat)
        return await self.get_chat(chat.id)  # type: ignore[return-value]

    async def media_profile_for_user(self, user_id: UUID) -> Profile | None:
        result = await self.session.execute(select(Profile).where(Profile.user_id == user_id))
        return result.scalar_one_or_none()
