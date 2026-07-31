"""User request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.utils.schemas import ORMModel
from app.utils.username import validate_username


class UserPublicResponse(ORMModel):
    id: UUID
    username: str
    display_name: str | None = None
    bio: str | None = None
    avatar_url: str | None = None
    is_online: bool
    last_seen_at: datetime | None = None
    created_at: datetime


class UserDetailResponse(UserPublicResponse):
    email: EmailStr
    role: str
    status: str
    is_email_verified: bool
    updated_at: datetime


class BlockRequest(BaseModel):
    user_id: UUID


class ReportRequest(BaseModel):
    user_id: UUID
    reason: str = Field(min_length=3, max_length=100)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("Reason must contain at least 3 characters")
        return stripped

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class FriendRequestCreate(BaseModel):
    user_id: UUID


class FriendRequestResponse(ORMModel):
    id: UUID
    from_user_id: UUID
    to_user_id: UUID
    status: str
    created_at: datetime
    updated_at: datetime


class UsernameUpdateRequest(BaseModel):
    username: str = Field(min_length=3, max_length=30)

    @field_validator("username")
    @classmethod
    def check_username(cls, value: str) -> str:
        return validate_username(value)
