"""Message data access layer."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.chats.models import Chat, ChatParticipant, ChatType
from app.media.models import MediaFile
from app.messages.models import (
    Message,
    MessageDeletion,
    MessageReaction,
    MessageReceipt,
)
from app.users.models import User


class MessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_participant(
        self,
        chat_id: UUID,
        user_id: UUID,
        *,
        for_update: bool = False,
    ) -> ChatParticipant | None:
        statement = (
            select(ChatParticipant)
            .join(Chat, Chat.id == ChatParticipant.chat_id)
            .where(
                ChatParticipant.chat_id == chat_id,
                ChatParticipant.user_id == user_id,
                ChatParticipant.left_at.is_(None),
                Chat.is_active.is_(True),
            )
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_direct_recipient(self, chat_id: UUID, sender_id: UUID) -> UUID | None:
        """Return the other participant's id when the chat is a direct (1:1) chat."""
        chat = await self.session.get(Chat, chat_id)
        if chat is None or chat.type != ChatType.DIRECT:
            return None
        result = await self.session.execute(
            select(ChatParticipant.user_id).where(
                ChatParticipant.chat_id == chat_id,
                ChatParticipant.user_id != sender_id,
                ChatParticipant.left_at.is_(None),
            )
        )
        return result.scalars().first()

    async def get_media(self, media_id: UUID) -> MediaFile | None:
        result = await self.session.execute(select(MediaFile).where(MediaFile.id == media_id))
        return result.scalar_one_or_none()

    def _message_options(self) -> tuple:
        return (
            selectinload(Message.sender).selectinload(User.profile),
            selectinload(Message.reply_to),
            selectinload(Message.reactions),
            selectinload(Message.receipts),
        )

    async def get_message(
        self,
        message_id: UUID,
        *,
        for_update: bool = False,
    ) -> Message | None:
        statement = select(Message).where(Message.id == message_id).options(*self._message_options())
        if for_update:
            statement = statement.with_for_update()
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def create_message(self, message: Message) -> Message:
        self.session.add(message)
        await self.session.flush()
        return message

    async def list_messages(
        self,
        chat_id: UUID,
        user_id: UUID,
        *,
        page: int,
        page_size: int,
    ) -> tuple[list[Message], int]:
        deleted_for_user = (
            select(MessageDeletion.id)
            .where(
                MessageDeletion.message_id == Message.id,
                MessageDeletion.user_id == user_id,
            )
            .exists()
        )
        filters = (Message.chat_id == chat_id, ~deleted_for_user)
        total = await self.session.scalar(
            select(func.count()).select_from(Message).where(*filters)
        )
        result = await self.session.execute(
            select(Message)
            .where(*filters)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(*self._message_options())
        )
        return list(result.scalars().all()), int(total or 0)

    async def touch_chat(
        self,
        chat_id: UUID,
        *,
        sent_at: datetime,
        preview: str,
        sender_id: UUID,
    ) -> None:
        await self.session.execute(
            update(Chat)
            .where(Chat.id == chat_id)
            .values(last_message_at=sent_at, last_message_preview=preview)
        )
        await self.session.execute(
            update(ChatParticipant)
            .where(
                ChatParticipant.chat_id == chat_id,
                ChatParticipant.user_id != sender_id,
                ChatParticipant.left_at.is_(None),
            )
            .values(
                unread_count=ChatParticipant.unread_count + 1,
                is_archived=False,
            )
        )
        await self.session.execute(
            update(ChatParticipant)
            .where(
                ChatParticipant.chat_id == chat_id,
                ChatParticipant.user_id == sender_id,
            )
            .values(last_read_at=sent_at)
        )

    async def update_deleted_preview(self, message: Message) -> None:
        await self.session.execute(
            update(Chat)
            .where(
                Chat.id == message.chat_id,
                Chat.last_message_at == message.created_at,
            )
            .values(last_message_preview="Message deleted")
        )

    async def add_deletion(self, message_id: UUID, user_id: UUID) -> None:
        statement = (
            insert(MessageDeletion)
            .values(message_id=message_id, user_id=user_id)
            .on_conflict_do_nothing(
                index_elements=[
                    MessageDeletion.message_id,
                    MessageDeletion.user_id,
                ]
            )
        )
        await self.session.execute(statement)

    async def add_reaction(self, message_id: UUID, user_id: UUID, emoji: str) -> bool:
        statement = (
            insert(MessageReaction)
            .values(message_id=message_id, user_id=user_id, emoji=emoji)
            .on_conflict_do_nothing(
                index_elements=[
                    MessageReaction.message_id,
                    MessageReaction.user_id,
                    MessageReaction.emoji,
                ]
            )
            .returning(MessageReaction.id)
        )
        return (await self.session.scalar(statement)) is not None

    async def remove_reaction(self, message_id: UUID, user_id: UUID, emoji: str) -> int:
        from sqlalchemy import delete

        result = await self.session.execute(
            delete(MessageReaction).where(
                MessageReaction.message_id == message_id,
                MessageReaction.user_id == user_id,
                MessageReaction.emoji == emoji,
            )
        )
        return int(result.rowcount or 0)

    async def mark_receipts_through(
        self,
        *,
        marker: Message,
        user_id: UUID,
        at: datetime,
        read: bool,
    ) -> None:
        columns = ["message_id", "user_id", "delivered_at"]
        selected = [
            Message.id,
            literal(user_id),
            literal(at),
        ]
        if read:
            columns.append("read_at")
            selected.append(literal(at))

        source = select(*selected).where(
            Message.chat_id == marker.chat_id,
            Message.created_at <= marker.created_at,
            Message.sender_id != user_id,
        )
        statement = insert(MessageReceipt).from_select(columns, source)
        if read:
            statement = statement.on_conflict_do_update(
                index_elements=[MessageReceipt.message_id, MessageReceipt.user_id],
                set_={"delivered_at": at, "read_at": at},
            )
        else:
            statement = statement.on_conflict_do_update(
                index_elements=[MessageReceipt.message_id, MessageReceipt.user_id],
                set_={"delivered_at": at},
            )
        await self.session.execute(statement)

    async def update_read_position(
        self,
        chat_id: UUID,
        user_id: UUID,
        *,
        read_at: datetime,
    ) -> None:
        await self.session.execute(
            update(ChatParticipant)
            .where(
                ChatParticipant.chat_id == chat_id,
                ChatParticipant.user_id == user_id,
            )
            .values(last_read_at=read_at, unread_count=0)
        )

    async def seen_by(self, message_id: UUID) -> list[tuple[MessageReceipt, User]]:
        result = await self.session.execute(
            select(MessageReceipt, User)
            .join(User, User.id == MessageReceipt.user_id)
            .where(
                MessageReceipt.message_id == message_id,
                MessageReceipt.read_at.is_not(None),
            )
            .order_by(MessageReceipt.read_at.asc())
            .options(selectinload(User.profile))
        )
        return list(result.tuples().all())
