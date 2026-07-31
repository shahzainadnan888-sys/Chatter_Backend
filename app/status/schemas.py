"""Status request and response schemas."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.status.models import StatusMediaType, StatusVisibility
from app.utils.schemas import ORMModel


class StatusAuthorResponse(BaseModel):
    id: UUID
    username: str
    display_name: str | None = None
    avatar_url: str | None = None


class StatusResponse(BaseModel):
    id: UUID
    author: StatusAuthorResponse
    kind: StatusMediaType
    media_type: StatusMediaType
    text: str | None = None
    media_url: str | None = None
    thumbnail_url: str | None = None
    caption: str | None = None
    emoji: str | None = None
    background_color: str | None = None
    visibility: StatusVisibility
    created_at: datetime
    expires_at: datetime
    viewed_at: datetime | None = None
    viewer_count: int = 0
    like_count: int = 0
    reply_count: int = 0
    liked_by_me: bool = False
    is_muted: bool = False
    is_own: bool = False


class StatusAuthorGroupResponse(BaseModel):
    author: StatusAuthorResponse
    statuses: list[StatusResponse]
    section: str  # recent | viewed | muted
    unseen_count: int
    latest_at: datetime


class StatusCreateRequest(BaseModel):
    media_type: StatusMediaType = StatusMediaType.TEXT
    kind: StatusMediaType | None = None
    caption: str | None = Field(default=None, max_length=500)
    text: str | None = Field(default=None, max_length=2000)
    emoji: str | None = Field(default=None, max_length=32)
    background_color: str | None = Field(default=None, max_length=32)
    media_id: UUID | None = None
    media_url: str | None = Field(default=None, max_length=1024)
    thumbnail_url: str | None = Field(default=None, max_length=1024)
    visibility: StatusVisibility = StatusVisibility.FRIENDS_AND_GROUPS

    @model_validator(mode="after")
    def normalize(self) -> StatusCreateRequest:
        if self.kind is not None:
            self.media_type = self.kind
        return self


class StatusViewRequest(BaseModel):
    status_id: UUID


class StatusReactRequest(BaseModel):
    status_id: UUID
    emoji: str = Field(default="❤️", min_length=1, max_length=32)


class StatusReplyRequest(BaseModel):
    status_id: UUID
    message: str = Field(min_length=1, max_length=2000)


class StatusMuteRequest(BaseModel):
    author_id: UUID


class StatusViewerResponse(BaseModel):
    user: StatusAuthorResponse
    viewed_at: datetime
    liked: bool = False
    replied: bool = False


class StatusReplyResponse(BaseModel):
    id: UUID
    author: StatusAuthorResponse
    text: str
    created_at: datetime


class StatusFeedResponse(BaseModel):
    success: bool = True
    data: list[StatusAuthorGroupResponse]


class StatusListResponse(BaseModel):
    success: bool = True
    data: list[StatusResponse]


class StatusDeleteResponse(BaseModel):
    success: bool = True
    message: str = "Status deleted"


class StatusMediaResponse(ORMModel):
    id: UUID
    status_id: UUID
    media_type: StatusMediaType
    url: str
    thumbnail_url: str | None
    sort_order: int
    created_at: datetime
