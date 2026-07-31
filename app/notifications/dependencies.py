"""Notification dependencies."""

from app.core.dependencies import DbSession
from app.notifications.services import NotificationService


async def get_notification_service(db: DbSession) -> NotificationService:
    return NotificationService(db)
