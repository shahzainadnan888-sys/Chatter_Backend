"""User settings model."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.users.models import User


class UserSettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "user_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    # Theme
    theme: Mapped[str] = mapped_column(String(32), default="system", nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)

    # Privacy
    show_last_seen: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_online_status: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_read_receipts: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    show_profile_photo: Mapped[str] = mapped_column(String(32), default="everyone", nullable=False)
    who_can_message: Mapped[str] = mapped_column(String(32), default="everyone", nullable=False)
    who_can_add_to_groups: Mapped[str] = mapped_column(String(32), default="everyone", nullable=False)

    # Notifications
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    message_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    group_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    call_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    mention_notifications: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notification_sound: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Security
    two_factor_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    login_alerts: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    extra: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="settings")
