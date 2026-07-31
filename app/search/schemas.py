"""Search response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class UserSearchResult(BaseModel):
    id: UUID
    username: str
    display_name: str | None
    avatar_url: str | None


class GroupSearchResult(BaseModel):
    id: UUID
    name: str
    description: str | None
    avatar_url: str | None
    member_count: int
    visibility: str


class MessageSearchResult(BaseModel):
    id: UUID
    chat_id: UUID
    sender_id: UUID
    content: str | None
    created_at: datetime


class FileSearchResult(BaseModel):
    id: UUID
    chat_id: UUID | None
    uploader_id: UUID
    filename: str | None
    url: str
    content_type: str | None
    bytes: int
    created_at: datetime
