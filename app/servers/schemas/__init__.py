"""Server Pydantic schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.servers.models.enums import (
    ChannelType,
    DefaultNotificationLevel,
    InviteType,
    MemberStatus,
    ServerVerificationLevel,
)
from app.utils.schemas import ORMModel


class UserBrief(BaseModel):
    id: UUID
    username: str
    display_name: str | None = None
    avatar_url: str | None = None
    is_online: bool = False


class ServerCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    icon_url: str | None = Field(default=None, max_length=1024)
    banner_url: str | None = Field(default=None, max_length=1024)


class ServerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    icon_url: str | None = Field(default=None, max_length=1024)
    banner_url: str | None = Field(default=None, max_length=1024)
    verification_level: ServerVerificationLevel | None = None
    default_notifications: DefaultNotificationLevel | None = None


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    position: int | None = Field(default=None, ge=0)


class CategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    position: int | None = Field(default=None, ge=0)


class ChannelCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: ChannelType = ChannelType.TEXT
    category_id: UUID | None = None
    topic: str | None = Field(default=None, max_length=1024)
    position: int | None = Field(default=None, ge=0)
    is_nsfw: bool = False
    slowmode_seconds: int = Field(default=0, ge=0, le=21600)
    bitrate: int | None = Field(default=None, ge=8000, le=384000)
    user_limit: int | None = Field(default=None, ge=0, le=99)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return value.strip().lower().replace(" ", "-")


class ChannelUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    topic: str | None = Field(default=None, max_length=1024)
    category_id: UUID | None = None
    position: int | None = Field(default=None, ge=0)
    is_nsfw: bool | None = None
    slowmode_seconds: int | None = Field(default=None, ge=0, le=21600)
    bitrate: int | None = Field(default=None, ge=8000, le=384000)
    user_limit: int | None = Field(default=None, ge=0, le=99)


class RoleCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    color: str | None = Field(default=None, max_length=16)
    permissions: list[str] = Field(default_factory=list)
    position: int | None = Field(default=None, ge=0)
    is_mentionable: bool = True
    hoist: bool = False


class RoleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    color: str | None = Field(default=None, max_length=16)
    permissions: list[str] | None = None
    position: int | None = Field(default=None, ge=0)
    is_mentionable: bool | None = None
    hoist: bool | None = None


class InviteCreateRequest(BaseModel):
    invite_type: InviteType = InviteType.PERMANENT
    max_uses: int | None = Field(default=None, ge=1, le=100000)
    expires_in_hours: int | None = Field(default=None, ge=1, le=8760)
    channel_id: UUID | None = None


class MemberUpdateRequest(BaseModel):
    nickname: str | None = Field(default=None, max_length=100)
    role_ids: list[UUID] | None = None


class MemberModerationRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    duration_minutes: int | None = Field(default=None, ge=1, le=40320)


class MessageCreateRequest(BaseModel):
    content: str | None = Field(default=None, max_length=4000)
    media_id: UUID | None = None
    reply_to_id: UUID | None = None

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class MessageUpdateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class ReactionRequest(BaseModel):
    emoji: str = Field(min_length=1, max_length=64)


class VoiceStateRequest(BaseModel):
    muted: bool | None = None
    deafened: bool | None = None
    camera_enabled: bool | None = None
    screen_sharing: bool | None = None


class JoinInviteRequest(BaseModel):
    code: str = Field(min_length=4, max_length=32)


class SearchRequest(BaseModel):
    q: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=20, ge=1, le=100)


class CategoryResponse(ORMModel):
    id: UUID
    server_id: UUID
    name: str
    position: int
    created_at: datetime


class ChannelResponse(ORMModel):
    id: UUID
    server_id: UUID
    category_id: UUID | None
    name: str
    topic: str | None
    type: ChannelType
    position: int
    is_nsfw: bool
    slowmode_seconds: int
    bitrate: int | None
    user_limit: int | None
    unread_count: int = 0
    created_at: datetime


class RoleResponse(ORMModel):
    id: UUID
    server_id: UUID
    name: str
    color: str | None
    position: int
    permissions: list[str]
    is_default: bool
    is_mentionable: bool
    hoist: bool
    created_at: datetime


class MemberResponse(BaseModel):
    id: UUID
    server_id: UUID
    user: UserBrief
    nickname: str | None
    status: MemberStatus
    joined_at: datetime
    muted_until: datetime | None
    timeout_until: datetime | None
    role_ids: list[UUID]
    permissions: list[str] = Field(default_factory=list)


class InviteResponse(ORMModel):
    id: UUID
    server_id: UUID
    creator_id: UUID
    code: str
    invite_type: InviteType
    max_uses: int | None
    uses: int
    expires_at: datetime | None
    channel_id: UUID | None
    is_active: bool
    created_at: datetime
    url: str | None = None


class ServerResponse(ORMModel):
    id: UUID
    name: str
    description: str | None
    icon_url: str | None
    banner_url: str | None
    owner_id: UUID
    invite_code: str
    verification_level: ServerVerificationLevel
    default_notifications: DefaultNotificationLevel
    is_public: bool
    member_count: int
    created_at: datetime
    updated_at: datetime | None = None


class ServerSidebarResponse(BaseModel):
    server: ServerResponse
    categories: list[CategoryResponse]
    channels: list[ChannelResponse]
    roles: list[RoleResponse]
    online_count: int
    my_permissions: list[str]


class ServerListItem(BaseModel):
    server: ServerResponse
    unread_count: int = 0
    is_owner: bool = False


class MessageReactionResponse(BaseModel):
    emoji: str
    count: int
    me: bool


class MessageResponse(BaseModel):
    id: UUID
    channel_id: UUID
    author: UserBrief
    content: str | None
    media_id: UUID | None
    media_url: str | None = None
    reply_to_id: UUID | None
    is_edited: bool
    edited_at: datetime | None
    is_pinned: bool
    mentions: dict[str, Any] | None
    reactions: list[MessageReactionResponse] = Field(default_factory=list)
    created_at: datetime


class VoiceParticipantResponse(BaseModel):
    user: UserBrief
    muted: bool = False
    deafened: bool = False
    camera_enabled: bool = False
    screen_sharing: bool = False
    joined_at: datetime


class MentionSuggestion(BaseModel):
    id: UUID
    username: str
    display_name: str | None = None
    type: str  # user | role | everyone | here


class SearchResultResponse(BaseModel):
    messages: list[MessageResponse] = Field(default_factory=list)
    members: list[MemberResponse] = Field(default_factory=list)
    channels: list[ChannelResponse] = Field(default_factory=list)
    files: list[dict[str, Any]] = Field(default_factory=list)


class EmojiCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    image_url: str = Field(min_length=1, max_length=1024)


class EmojiResponse(ORMModel):
    id: UUID
    server_id: UUID
    name: str
    image_url: str
    created_by: UUID | None
    created_at: datetime


class SuccessResponse(BaseModel):
    success: bool = True
    message: str = "ok"
