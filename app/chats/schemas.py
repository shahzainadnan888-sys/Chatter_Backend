"""Chat API request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.chats.models import ChatType
from app.utils.schemas import ORMModel


class CreateChatRequest(BaseModel):
    participant_username: str = Field(min_length=3, max_length=30)
    title: str | None = Field(default=None, max_length=255)

    @field_validator("participant_username")
    @classmethod
    def normalize_username(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ChatActionRequest(BaseModel):
    chat_id: UUID


class ChatParticipantResponse(ORMModel):
    user_id: UUID
    username: str
    display_name: str | None = None
    avatar_url: str | None = None
    is_online: bool
    joined_at: datetime


class ChatResponse(ORMModel):
    id: UUID
    type: ChatType
    title: str | None
    last_message_at: datetime | None
    last_message_preview: str | None
    is_active: bool
    is_archived: bool
    is_favorite: bool
    is_muted: bool
    muted_until: datetime | None
    unread_count: int
    created_at: datetime
    updated_at: datetime
    participants: list[ChatParticipantResponse]


class ChatListItem(ORMModel):
    id: UUID
    type: ChatType
    title: str | None
    avatar_url: str | None = None
    last_message_at: datetime | None
    last_message_preview: str | None
    is_archived: bool
    is_favorite: bool
    is_muted: bool
    muted_until: datetime | None
    unread_count: int
    participant_count: int
    updated_at: datetime
