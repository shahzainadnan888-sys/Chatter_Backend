"""Chat business logic."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.chats.models import Chat, ChatParticipant, ChatType
from app.chats.repository import ChatRepository
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.users.models import User, UserStatus
from app.utils.schemas import paginated


class ChatService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = ChatRepository(session)
        self.session = session

    async def create_direct_chat(
        self,
        *,
        current_user: User,
        participant_username: str,
        title: str | None,
    ) -> dict[str, Any]:
        other_user = await self.repo.get_user_by_username(participant_username)
        if other_user is None or other_user.status == UserStatus.DELETED:
            raise NotFoundError("User not found")
        if other_user.status != UserStatus.ACTIVE:
            raise ForbiddenError("This user is not available for chat")
        if other_user.id == current_user.id:
            raise ConflictError("You cannot create a direct chat with yourself")

        await self.repo.lock_direct_pair(current_user.id, other_user.id)
        chat = await self.repo.find_direct_chat(current_user.id, other_user.id)
        if chat is None:
            chat = await self.repo.create_direct_chat(
                current_user.id,
                other_user.id,
                title=title,
                joined_at=datetime.now(UTC),
            )
        else:
            membership = self._membership(chat, current_user.id)
            if membership is None:
                raise ConflictError("Direct chat participant data is inconsistent")
            if membership.left_at is not None:
                membership.left_at = None
                membership.joined_at = datetime.now(UTC)
                membership.is_archived = False
            chat.is_active = True

        await self.session.commit()
        chat = await self.repo.get_chat(chat.id)
        if chat is None:
            raise NotFoundError("Chat not found after creation")
        return self._chat_response(chat, current_user.id)

    async def list_chats(
        self,
        *,
        user_id: UUID,
        page: int,
        page_size: int,
        archived: bool,
    ) -> dict[str, Any]:
        chats, total = await self.repo.list_chats(
            user_id,
            page=page,
            page_size=page_size,
            archived=archived,
        )
        return paginated(
            [self._list_item(chat, user_id) for chat in chats],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_chat(self, *, chat_id: UUID, user_id: UUID) -> dict[str, Any]:
        chat = await self._authorized_chat(chat_id, user_id)
        return self._chat_response(chat, user_id)

    async def leave_chat(self, *, chat_id: UUID, user_id: UUID) -> None:
        participant = await self._active_participant(chat_id, user_id, for_update=True)
        participant.left_at = datetime.now(UTC)
        participant.is_archived = True
        participant.unread_count = 0
        await self.session.commit()

    async def set_archived(self, *, chat_id: UUID, user_id: UUID, value: bool) -> None:
        participant = await self._active_participant(chat_id, user_id, for_update=True)
        participant.is_archived = value
        await self.session.commit()

    async def set_favorite(self, *, chat_id: UUID, user_id: UUID, value: bool) -> None:
        participant = await self._active_participant(chat_id, user_id, for_update=True)
        participant.is_favorite = value
        await self.session.commit()

    async def set_muted(self, *, chat_id: UUID, user_id: UUID, value: bool) -> None:
        participant = await self._active_participant(chat_id, user_id, for_update=True)
        participant.is_muted = value
        if not value:
            participant.muted_until = None
        await self.session.commit()

    async def _authorized_chat(self, chat_id: UUID, user_id: UUID) -> Chat:
        chat = await self.repo.get_chat(chat_id)
        if chat is None or not chat.is_active:
            raise NotFoundError("Chat not found")
        participant = self._membership(chat, user_id)
        if participant is None or participant.left_at is not None:
            raise ForbiddenError("You are not a participant in this chat")
        return chat

    async def _active_participant(
        self,
        chat_id: UUID,
        user_id: UUID,
        *,
        for_update: bool,
    ) -> ChatParticipant:
        participant = await self.repo.get_participant(
            chat_id,
            user_id,
            for_update=for_update,
        )
        if participant is None or participant.left_at is not None:
            raise ForbiddenError("You are not a participant in this chat")
        return participant

    @staticmethod
    def _membership(chat: Chat, user_id: UUID) -> ChatParticipant | None:
        return next((item for item in chat.participants if item.user_id == user_id), None)

    @staticmethod
    def _active_participants(chat: Chat) -> list[ChatParticipant]:
        return [participant for participant in chat.participants if participant.left_at is None]

    def _display(self, chat: Chat, user_id: UUID) -> tuple[str | None, str | None]:
        if chat.type == ChatType.DIRECT:
            other = next(
                (
                    participant.user
                    for participant in chat.participants
                    if participant.user_id != user_id
                ),
                None,
            )
            if other is not None:
                profile = other.profile
                return (
                    chat.title or (profile.display_name if profile else None) or other.username,
                    profile.avatar_url if profile else None,
                )
        return chat.title, None

    def _chat_response(self, chat: Chat, user_id: UUID) -> dict[str, Any]:
        membership = self._membership(chat, user_id)
        if membership is None:
            raise ForbiddenError("You are not a participant in this chat")
        title, _ = self._display(chat, user_id)
        participants = []
        for participant in self._active_participants(chat):
            profile = participant.user.profile
            participants.append(
                {
                    "user_id": participant.user_id,
                    "username": participant.user.username,
                    "display_name": profile.display_name if profile else None,
                    "avatar_url": profile.avatar_url if profile else None,
                    "is_online": participant.user.is_online,
                    "joined_at": participant.joined_at,
                }
            )
        return {
            "id": chat.id,
            "type": chat.type,
            "title": title,
            "last_message_at": chat.last_message_at,
            "last_message_preview": chat.last_message_preview,
            "is_active": chat.is_active,
            "is_archived": membership.is_archived,
            "is_favorite": membership.is_favorite,
            "is_muted": membership.is_muted,
            "muted_until": membership.muted_until,
            "unread_count": membership.unread_count,
            "created_at": chat.created_at,
            "updated_at": chat.updated_at,
            "participants": participants,
        }

    def _list_item(self, chat: Chat, user_id: UUID) -> dict[str, Any]:
        membership = self._membership(chat, user_id)
        if membership is None:
            raise ForbiddenError("You are not a participant in this chat")
        title, avatar_url = self._display(chat, user_id)
        return {
            "id": chat.id,
            "type": chat.type,
            "title": title,
            "avatar_url": avatar_url,
            "last_message_at": chat.last_message_at,
            "last_message_preview": chat.last_message_preview,
            "is_archived": membership.is_archived,
            "is_favorite": membership.is_favorite,
            "is_muted": membership.is_muted,
            "muted_until": membership.muted_until,
            "unread_count": membership.unread_count,
            "participant_count": len(self._active_participants(chat)),
            "updated_at": chat.updated_at,
        }
