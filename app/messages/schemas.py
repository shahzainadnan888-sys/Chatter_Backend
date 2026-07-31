"""Message API request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.messages.models import MessageType
from app.utils.schemas import ORMModel


class SendMessageRequest(BaseModel):
    chat_id: UUID
    content: str | None = Field(default=None, max_length=10_000)
    type: MessageType = MessageType.TEXT
    media_id: UUID | None = None
    reply_to_id: UUID | None = None

    @model_validator(mode="after")
    def validate_payload(self) -> "SendMessageRequest":
        if self.content is not None:
            self.content = self.content.strip() or None
        if self.type == MessageType.TEXT and not self.content:
            raise ValueError("Text messages require content")
        if self.type in {
            MessageType.IMAGE,
            MessageType.VIDEO,
            MessageType.DOCUMENT,
            MessageType.VOICE,
        } and self.media_id is None:
            raise ValueError(f"{self.type.value} messages require media_id")
        return self


class EditMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=10_000)


class MessageIdRequest(BaseModel):
    message_id: UUID


class ReactRequest(MessageIdRequest):
    emoji: str = Field(min_length=1, max_length=32)


class ForwardRequest(MessageIdRequest):
    target_chat_id: UUID


class ReplyRequest(BaseModel):
    chat_id: UUID
    reply_to_id: UUID
    content: str | None = Field(default=None, max_length=10_000)
    type: MessageType = MessageType.TEXT
    media_id: UUID | None = None

    @model_validator(mode="after")
    def validate_payload(self) -> "ReplyRequest":
        if self.content is not None:
            self.content = self.content.strip() or None
        if self.type == MessageType.TEXT and not self.content:
            raise ValueError("Text replies require content")
        if self.type in {
            MessageType.IMAGE,
            MessageType.VIDEO,
            MessageType.DOCUMENT,
            MessageType.VOICE,
        } and self.media_id is None:
            raise ValueError(f"{self.type.value} replies require media_id")
        return self


class PinRequest(MessageIdRequest):
    pass


class ReadRequest(MessageIdRequest):
    pass


class DeliveredRequest(MessageIdRequest):
    pass


class MessageSenderResponse(ORMModel):
    id: UUID
    username: str
    display_name: str | None = None
    avatar_url: str | None = None


class MessageReactionResponse(ORMModel):
    user_id: UUID
    emoji: str
    created_at: datetime


class ReplyPreviewResponse(ORMModel):
    id: UUID
    sender_id: UUID
    type: MessageType
    content: str | None
    is_deleted: bool
    deleted_for_everyone: bool


class MessageResponse(ORMModel):
    id: UUID
    chat_id: UUID
    sender: MessageSenderResponse
    type: MessageType
    content: str | None
    media_id: UUID | None
    reply_to: ReplyPreviewResponse | None
    forwarded_from_id: UUID | None
    is_edited: bool
    edited_at: datetime | None
    is_deleted: bool
    deleted_for_everyone: bool
    deleted_at: datetime | None
    is_pinned: bool
    reactions: list[MessageReactionResponse]
    delivered_count: int
    read_count: int
    created_at: datetime
    updated_at: datetime


class SeenByResponse(ORMModel):
    user_id: UUID
    username: str
    display_name: str | None = None
    avatar_url: str | None = None
    delivered_at: datetime | None
    read_at: datetime
