"""Message business logic."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.messages.models import Message, MessageType
from app.messages.repository import MessageRepository
from app.notifications.models import NotificationType
from app.notifications.services import NotificationService
from app.users.models import User
from app.utils.schemas import paginated

DELETE_FOR_EVERYONE_WINDOW = timedelta(hours=24)
USER_FORBIDDEN_MESSAGE_TYPES = {
    MessageType.SYSTEM,
    MessageType.ANNOUNCEMENT,
}


class MessageService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = MessageRepository(session)
        self.session = session
        self.notifications = NotificationService(session)

    async def send_message(
        self,
        *,
        current_user: User,
        chat_id: UUID,
        content: str | None,
        message_type: MessageType,
        media_id: UUID | None,
        reply_to_id: UUID | None,
    ) -> dict[str, Any]:
        return await self._send(
            current_user=current_user,
            chat_id=chat_id,
            content=content,
            message_type=message_type,
            media_id=media_id,
            reply_to_id=reply_to_id,
        )

    async def reply(
        self,
        *,
        current_user: User,
        chat_id: UUID,
        reply_to_id: UUID,
        content: str | None,
        message_type: MessageType,
        media_id: UUID | None,
    ) -> dict[str, Any]:
        return await self._send(
            current_user=current_user,
            chat_id=chat_id,
            content=content,
            message_type=message_type,
            media_id=media_id,
            reply_to_id=reply_to_id,
        )

    async def forward(
        self,
        *,
        current_user: User,
        message_id: UUID,
        target_chat_id: UUID,
    ) -> dict[str, Any]:
        source = await self._message(message_id)
        await self._require_participant(source.chat_id, current_user.id)
        await self._require_participant(target_chat_id, current_user.id)
        if source.deleted_for_everyone:
            raise ValidationError("Deleted messages cannot be forwarded")

        return await self._send(
            current_user=current_user,
            chat_id=target_chat_id,
            content=source.content,
            message_type=source.type,
            media_id=source.media_id,
            reply_to_id=None,
            forwarded_from_id=source.forwarded_from_id or source.id,
            validate_media_owner=False,
        )

    async def list_messages(
        self,
        *,
        chat_id: UUID,
        user_id: UUID,
        page: int,
        page_size: int,
    ) -> dict[str, Any]:
        await self._require_participant(chat_id, user_id)
        messages, total = await self.repo.list_messages(
            chat_id,
            user_id,
            page=page,
            page_size=page_size,
        )
        return paginated(
            [self._response(message) for message in messages],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def edit_message(
        self,
        *,
        message_id: UUID,
        user_id: UUID,
        content: str,
    ) -> dict[str, Any]:
        message = await self._message(message_id, for_update=True)
        await self._require_participant(message.chat_id, user_id)
        if message.sender_id != user_id:
            raise ForbiddenError("You can only edit your own messages")
        if message.deleted_for_everyone:
            raise ValidationError("Deleted messages cannot be edited")

        content = content.strip()
        if not content:
            raise ValidationError("Message content cannot be empty")
        message.content = content
        message.is_edited = True
        message.edited_at = datetime.now(UTC)
        await self._refresh_preview_if_latest(message, self._preview(message.type, content))
        await self.session.commit()
        return self._response(await self._reloaded(message.id))

    async def delete_for_me(self, *, message_id: UUID, user_id: UUID) -> None:
        message = await self._message(message_id)
        await self._require_participant(message.chat_id, user_id)
        await self.repo.add_deletion(message.id, user_id)
        await self.session.commit()

    async def delete_for_everyone(self, *, message_id: UUID, user_id: UUID) -> None:
        message = await self._message(message_id, for_update=True)
        await self._require_participant(message.chat_id, user_id)
        if message.sender_id != user_id:
            raise ForbiddenError("You can only delete your own messages for everyone")
        if message.deleted_for_everyone:
            return
        created_at = message.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        if datetime.now(UTC) - created_at > DELETE_FOR_EVERYONE_WINDOW:
            raise ForbiddenError("The delete-for-everyone window has expired")

        message.content = None
        message.media_id = None
        message.metadata_json = None
        message.is_deleted = True
        message.deleted_for_everyone = True
        message.deleted_at = datetime.now(UTC)
        await self.repo.update_deleted_preview(message)
        await self.session.commit()

    async def react(
        self,
        *,
        message_id: UUID,
        user_id: UUID,
        emoji: str,
    ) -> dict[str, Any]:
        message = await self._message(message_id)
        await self._require_participant(message.chat_id, user_id)
        if message.deleted_for_everyone:
            raise ValidationError("Deleted messages cannot be reacted to")
        emoji = emoji.strip()
        if not emoji:
            raise ValidationError("Emoji cannot be empty")
        created = await self.repo.add_reaction(message.id, user_id, emoji)
        if not created:
            raise ConflictError("Reaction already exists")
        await self.session.commit()
        return self._response(await self._reloaded(message.id))

    async def remove_reaction(
        self,
        *,
        message_id: UUID,
        user_id: UUID,
        emoji: str,
    ) -> None:
        message = await self._message(message_id)
        await self._require_participant(message.chat_id, user_id)
        await self.repo.remove_reaction(message.id, user_id, emoji.strip())
        await self.session.commit()

    async def set_pinned(
        self,
        *,
        message_id: UUID,
        user_id: UUID,
        value: bool,
    ) -> dict[str, Any]:
        message = await self._message(message_id, for_update=True)
        await self._require_participant(message.chat_id, user_id)
        if message.deleted_for_everyone and value:
            raise ValidationError("Deleted messages cannot be pinned")
        message.is_pinned = value
        await self.session.commit()
        return self._response(await self._reloaded(message.id))

    async def mark_read(self, *, message_id: UUID, user_id: UUID) -> None:
        marker = await self._message(message_id)
        await self._require_participant(marker.chat_id, user_id)
        now = datetime.now(UTC)
        await self.repo.mark_receipts_through(
            marker=marker,
            user_id=user_id,
            at=now,
            read=True,
        )
        await self.repo.update_read_position(marker.chat_id, user_id, read_at=now)
        await self.session.commit()

    async def mark_delivered(self, *, message_id: UUID, user_id: UUID) -> None:
        marker = await self._message(message_id)
        await self._require_participant(marker.chat_id, user_id)
        await self.repo.mark_receipts_through(
            marker=marker,
            user_id=user_id,
            at=datetime.now(UTC),
            read=False,
        )
        await self.session.commit()

    async def seen_by(self, *, message_id: UUID, user_id: UUID) -> list[dict[str, Any]]:
        message = await self._message(message_id)
        await self._require_participant(message.chat_id, user_id)
        seen = await self.repo.seen_by(message.id)
        return [
            {
                "user_id": user.id,
                "username": user.username,
                "display_name": user.profile.display_name if user.profile else None,
                "avatar_url": user.profile.avatar_url if user.profile else None,
                "delivered_at": receipt.delivered_at,
                "read_at": receipt.read_at,
            }
            for receipt, user in seen
            if receipt.read_at is not None
        ]

    async def _send(
        self,
        *,
        current_user: User,
        chat_id: UUID,
        content: str | None,
        message_type: MessageType,
        media_id: UUID | None,
        reply_to_id: UUID | None,
        forwarded_from_id: UUID | None = None,
        validate_media_owner: bool = True,
    ) -> dict[str, Any]:
        await self._require_participant(chat_id, current_user.id)
        if message_type in USER_FORBIDDEN_MESSAGE_TYPES:
            raise ForbiddenError(f"Users cannot send {message_type.value} messages")

        if reply_to_id is not None:
            reply_to = await self._message(reply_to_id)
            if reply_to.chat_id != chat_id:
                raise ValidationError("Reply target must belong to the same chat")
            if reply_to.deleted_for_everyone:
                raise ValidationError("Cannot reply to a deleted message")

        if media_id is not None and validate_media_owner:
            media = await self.repo.get_media(media_id)
            if media is None:
                raise NotFoundError("Media file not found")
            if media.uploader_id != current_user.id:
                raise ForbiddenError("You do not own this media file")
            if media.chat_id is not None and media.chat_id != chat_id:
                raise ValidationError("Media file belongs to another chat")
            if media.chat_id is None:
                media.chat_id = chat_id

        message = Message(
            chat_id=chat_id,
            sender_id=current_user.id,
            type=message_type,
            content=content,
            media_id=media_id,
            reply_to_id=reply_to_id,
            forwarded_from_id=forwarded_from_id,
        )
        await self.repo.create_message(message)
        await self.repo.touch_chat(
            chat_id,
            sent_at=message.created_at,
            preview=self._preview(message_type, content),
            sender_id=current_user.id,
        )
        await self.session.commit()
        await self._notify_direct_recipient(
            chat_id=chat_id, message=message, current_user=current_user
        )
        return self._response(await self._reloaded(message.id))

    async def _notify_direct_recipient(
        self, *, chat_id: UUID, message: Message, current_user: User
    ) -> None:
        if message.type in USER_FORBIDDEN_MESSAGE_TYPES:
            return
        recipient_id = await self.repo.get_direct_recipient(chat_id, current_user.id)
        if recipient_id is None:
            return
        profile = current_user.profile
        await self.notifications.notify(
            recipient_id,
            type=NotificationType.MESSAGE,
            title=profile.display_name if profile else current_user.username,
            body=self._preview(message.type, message.content),
            actor_id=current_user.id,
            data={
                "chat_id": str(chat_id),
                "message_id": str(message.id),
                "actor_username": current_user.username,
                "actor_display_name": profile.display_name if profile else None,
                "actor_avatar_url": profile.avatar_url if profile else None,
            },
        )

    async def _require_participant(self, chat_id: UUID, user_id: UUID) -> None:
        if await self.repo.get_participant(chat_id, user_id) is None:
            raise ForbiddenError("You are not a participant in this chat")

    async def _message(self, message_id: UUID, *, for_update: bool = False) -> Message:
        message = await self.repo.get_message(message_id, for_update=for_update)
        if message is None:
            raise NotFoundError("Message not found")
        return message

    async def _reloaded(self, message_id: UUID) -> Message:
        message = await self.repo.get_message(message_id)
        if message is None:
            raise NotFoundError("Message not found")
        return message

    async def _refresh_preview_if_latest(self, message: Message, preview: str) -> None:
        from sqlalchemy import update

        from app.chats.models import Chat

        await self.session.execute(
            update(Chat)
            .where(
                Chat.id == message.chat_id,
                Chat.last_message_at == message.created_at,
            )
            .values(last_message_preview=preview)
        )

    @staticmethod
    def _preview(message_type: MessageType, content: str | None) -> str:
        if content:
            return content[:500]
        labels = {
            MessageType.IMAGE: "Photo",
            MessageType.VIDEO: "Video",
            MessageType.DOCUMENT: "Document",
            MessageType.VOICE: "Voice message",
            MessageType.LOCATION: "Location",
            MessageType.POLL: "Poll",
        }
        return labels.get(message_type, "Message")

    @staticmethod
    def _response(message: Message) -> dict[str, Any]:
        profile = message.sender.profile
        reply_to = message.reply_to
        return {
            "id": message.id,
            "chat_id": message.chat_id,
            "sender": {
                "id": message.sender.id,
                "username": message.sender.username,
                "display_name": profile.display_name if profile else None,
                "avatar_url": profile.avatar_url if profile else None,
            },
            "type": message.type,
            "content": None if message.deleted_for_everyone else message.content,
            "media_id": None if message.deleted_for_everyone else message.media_id,
            "reply_to": (
                {
                    "id": reply_to.id,
                    "sender_id": reply_to.sender_id,
                    "type": reply_to.type,
                    "content": None if reply_to.deleted_for_everyone else reply_to.content,
                    "is_deleted": reply_to.is_deleted,
                    "deleted_for_everyone": reply_to.deleted_for_everyone,
                }
                if reply_to is not None
                else None
            ),
            "forwarded_from_id": message.forwarded_from_id,
            "is_edited": message.is_edited,
            "edited_at": message.edited_at,
            "is_deleted": message.is_deleted,
            "deleted_for_everyone": message.deleted_for_everyone,
            "deleted_at": message.deleted_at,
            "is_pinned": message.is_pinned,
            "reactions": [
                {
                    "user_id": reaction.user_id,
                    "emoji": reaction.emoji,
                    "created_at": reaction.created_at,
                }
                for reaction in message.reactions
            ],
            "delivered_count": sum(
                receipt.delivered_at is not None for receipt in message.receipts
            ),
            "read_count": sum(receipt.read_at is not None for receipt in message.receipts),
            "created_at": message.created_at,
            "updated_at": message.updated_at,
        }
