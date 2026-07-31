"""Group request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.groups.models import GroupMemberRole, GroupVisibility
from app.utils.schemas import ORMModel


class GroupCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=5000)
    avatar_url: str | None = Field(default=None, max_length=1024)
    visibility: GroupVisibility = GroupVisibility.PRIVATE
    max_members: int = Field(default=500, ge=2, le=5000)


class GroupUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=5000)
    avatar_url: str | None = Field(default=None, max_length=1024)
    visibility: GroupVisibility | None = None
    max_members: int | None = Field(default=None, ge=2, le=5000)


class GroupResponse(ORMModel):
    id: UUID
    name: str
    description: str | None
    avatar_url: str | None
    visibility: GroupVisibility
    invite_code: str
    owner_id: UUID
    member_count: int
    max_members: int
    is_active: bool
    created_at: datetime


class GroupJoinRequest(BaseModel):
    invite_code: str = Field(min_length=1, max_length=32)


class GroupActionRequest(BaseModel):
    group_id: UUID


class GroupInviteRequest(GroupActionRequest):
    invited_user_id: UUID | None = None
    email: EmailStr | None = None
    expires_in_hours: int = Field(default=72, ge=1, le=720)

    @model_validator(mode="after")
    def require_recipient(self):
        if self.invited_user_id is None and self.email is None:
            raise ValueError("invited_user_id or email is required")
        return self


class GroupInviteResponse(ORMModel):
    id: UUID
    group_id: UUID
    invited_by_id: UUID
    invited_user_id: UUID | None
    email: EmailStr | None
    token: str
    expires_at: datetime


class RemoveMemberRequest(GroupActionRequest):
    user_id: UUID


class MemberRoleRequest(RemoveMemberRequest):
    role: GroupMemberRole


class AnnouncementCreateRequest(GroupActionRequest):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    is_pinned: bool = True


class AnnouncementResponse(ORMModel):
    id: UUID
    group_id: UUID
    author_id: UUID
    title: str
    body: str
    is_pinned: bool
    created_at: datetime


class PollCreateRequest(GroupActionRequest):
    question: str = Field(min_length=1, max_length=500)
    options: list[str] = Field(min_length=2, max_length=20)
    is_anonymous: bool = False
    allows_multiple: bool = False
    closes_at: datetime | None = None


class PollOptionResponse(ORMModel):
    id: UUID
    text: str
    vote_count: int
    position: int


class PollResponse(ORMModel):
    id: UUID
    group_id: UUID
    author_id: UUID
    question: str
    is_anonymous: bool
    allows_multiple: bool
    closes_at: datetime | None
    is_closed: bool
    options: list[PollOptionResponse]
    created_at: datetime
