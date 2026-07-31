"""Notification persistence."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.notifications.models import Notification, NotificationType


class NotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        user_id: UUID,
        type: NotificationType,
        title: str,
        body: str | None = None,
        actor_id: UUID | None = None,
        data: dict[str, Any] | None = None,
    ) -> Notification:
        notification = Notification(
            user_id=user_id,
            actor_id=actor_id,
            type=type,
            title=title,
            body=body,
            data=data,
        )
        self.session.add(notification)
        await self.session.flush()
        return notification

    async def list(
        self, user_id: UUID, *, offset: int, limit: int, unread_only: bool
    ) -> tuple[list[Notification], int, int]:
        filters = [Notification.user_id == user_id]
        if unread_only:
            filters.append(Notification.is_read.is_(False))
        rows = await self.session.execute(
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        total = await self.session.scalar(select(func.count()).select_from(Notification).where(*filters))
        unread = await self.session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        )
        return list(rows.scalars()), int(total or 0), int(unread or 0)

    async def mark_read(self, user_id: UUID, ids: list[UUID] | None = None) -> int:
        statement = update(Notification).where(
            Notification.user_id == user_id, Notification.is_read.is_(False)
        )
        if ids is not None:
            statement = statement.where(Notification.id.in_(ids))
        result = await self.session.execute(
            statement.values(is_read=True, read_at=datetime.now(UTC))
        )
        return int(result.rowcount or 0)

    async def delete(self, user_id: UUID, notification_id: UUID) -> int:
        result = await self.session.execute(
            delete(Notification).where(
                Notification.id == notification_id, Notification.user_id == user_id
            )
        )
        return int(result.rowcount or 0)
