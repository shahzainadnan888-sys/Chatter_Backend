"""Notification API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import CurrentUser
from app.notifications.dependencies import get_notification_service
from app.notifications.schemas import (
    MarkReadRequest,
    MutationCountResponse,
    NotificationListResponse,
)
from app.notifications.services import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])
Service = Annotated[NotificationService, Depends(get_notification_service)]


@router.get("/", response_model=NotificationListResponse)
async def list_notifications(
    current_user: CurrentUser,
    service: Service,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    unread_only: bool = False,
) -> NotificationListResponse:
    items, total, unread = await service.list(current_user.id, page, page_size, unread_only)
    return NotificationListResponse(items=items, total=total, unread_count=unread)


@router.patch("/read", response_model=MutationCountResponse)
async def mark_read(
    body: MarkReadRequest, current_user: CurrentUser, service: Service
) -> MutationCountResponse:
    return MutationCountResponse(updated=await service.mark_read(current_user.id, body.notification_ids))


@router.patch("/read-all", response_model=MutationCountResponse)
async def mark_all_read(current_user: CurrentUser, service: Service) -> MutationCountResponse:
    return MutationCountResponse(updated=await service.mark_read(current_user.id))


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_notification(
    notification_id: UUID, current_user: CurrentUser, service: Service
) -> None:
    await service.delete(current_user.id, notification_id)
