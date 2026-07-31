"""Notification schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.notifications.models import NotificationType
from app.utils.schemas import ORMModel


class NotificationResponse(ORMModel):
    id: UUID
    actor_id: UUID | None
    type: NotificationType
    title: str
    body: str | None
    data: dict | None
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class NotificationListResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int


class MarkReadRequest(BaseModel):
    notification_ids: list[UUID] = Field(min_length=1, max_length=100)


class MutationCountResponse(BaseModel):
    success: bool = True
    updated: int
