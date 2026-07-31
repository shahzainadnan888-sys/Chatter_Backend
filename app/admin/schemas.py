"""Admin API schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.users.models import UserRole, UserStatus
from app.utils.schemas import ORMModel


class AdminUserResponse(ORMModel):
    id: UUID
    email: str
    username: str
    role: UserRole
    status: UserStatus
    is_email_verified: bool
    created_at: datetime


class ReportResponse(ORMModel):
    id: UUID
    reporter_id: UUID
    reported_user_id: UUID | None
    reported_message_id: UUID | None
    reported_group_id: UUID | None
    reason: str
    description: str | None
    status: str
    created_at: datetime


class AdminGroupResponse(ORMModel):
    id: UUID
    name: str
    owner_id: UUID
    member_count: int
    is_active: bool
    created_at: datetime


class AuditLogResponse(ORMModel):
    id: UUID
    actor_id: UUID | None
    action: str
    target_type: str | None
    target_id: str | None
    ip_address: str | None
    details: dict | None
    message: str | None
    created_at: datetime


class DashboardResponse(BaseModel):
    users: int
    active_users: int
    suspended_users: int
    groups: int
    messages: int
    open_reports: int


class AnalyticsResponse(DashboardResponse):
    new_users_30d: int
    messages_24h: int
    active_groups: int


class UserActionRequest(BaseModel):
    user_id: UUID
    reason: str | None = Field(default=None, max_length=1_000)
    suspended_until: datetime | None = None


class UserRoleRequest(BaseModel):
    user_id: UUID
    role: UserRole
