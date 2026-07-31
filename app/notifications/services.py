"""Notification business logic."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.notifications.models import Notification, NotificationType
from app.notifications.repository import NotificationRepository
from app.websocket.connection_manager import manager
from app.websocket.schemas import WebSocketEvent


class NotificationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = NotificationRepository(session)

    async def list(self, user_id: UUID, page: int, page_size: int, unread_only: bool):
        return await self.repo.list(
            user_id, offset=(page - 1) * page_size, limit=page_size, unread_only=unread_only
        )

    async def mark_read(self, user_id: UUID, ids: list[UUID] | None = None) -> int:
        count = await self.repo.mark_read(user_id, ids)
        await self.session.commit()
        return count

    async def delete(self, user_id: UUID, notification_id: UUID) -> None:
        if not await self.repo.delete(user_id, notification_id):
            raise NotFoundError("Notification not found")
        await self.session.commit()

    async def notify(
        self,
        user_id: UUID,
        *,
        type: NotificationType,
        title: str,
        body: str | None = None,
        actor_id: UUID | None = None,
        data: dict[str, Any] | None = None,
    ) -> Notification:
        """Create a notification and fan it out to the user's live connections."""
        notification = await self.repo.create(
            user_id=user_id,
            type=type,
            title=title,
            body=body,
            actor_id=actor_id,
            data=data,
        )
        await self.session.commit()
        event = WebSocketEvent(
            type="notification.created",
            sender_id=actor_id,
            room=f"notifications:{user_id}",
            payload={
                "id": str(notification.id),
                "type": notification.type.value,
                "title": notification.title,
                "body": notification.body,
                "data": notification.data,
                "actor_id": str(notification.actor_id) if notification.actor_id else None,
                "is_read": notification.is_read,
                "created_at": notification.created_at.isoformat(),
            },
        )
        await manager.send_to_user(user_id, event)
        return notification
