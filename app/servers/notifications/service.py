"""Server notification helpers using the shared notifications table."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.notifications.models import Notification, NotificationType
from app.websocket.connection_manager import manager
from app.websocket.schemas import WebSocketEvent


async def create_server_notification(
    session: AsyncSession,
    *,
    user_id: UUID,
    actor_id: UUID | None,
    ntype: NotificationType,
    title: str,
    body: str | None = None,
    data: dict[str, Any] | None = None,
) -> Notification:
    notification = Notification(
        user_id=user_id,
        actor_id=actor_id,
        type=ntype,
        title=title,
        body=body,
        data=data or {},
    )
    session.add(notification)
    await session.flush()
    await manager.send_to_user(
        user_id,
        WebSocketEvent(
            type="notification_created",
            sender_id=actor_id,
            room=f"notifications:{user_id}",
            payload={
                "id": str(notification.id),
                "type": ntype.value,
                "title": title,
                "body": body,
                "data": data or {},
            },
        ),
    )
    return notification
