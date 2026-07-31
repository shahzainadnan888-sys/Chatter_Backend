"""Status (Stories) domain models."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.media.models import MediaFile
    from app.users.models import User


class StatusMediaType(str, enum.Enum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    VOICE = "voice"


class StatusVisibility(str, enum.Enum):
    FRIENDS = "friends"
    FRIENDS_AND_GROUPS = "friends_and_groups"


class Status(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "statuses"
    __table_args__ = (
        Index("ix_statuses_user_expires", "user_id", "expires_at"),
        Index("ix_statuses_expires_at", "expires_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    caption: Mapped[str | None] = mapped_column(String(500), nullable=True)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    emoji: Mapped[str | None] = mapped_column(String(32), nullable=True)
    background_color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    media_type: Mapped[StatusMediaType] = mapped_column(
        Enum(
            StatusMediaType,
            name="status_media_type",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    media_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    media_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("media_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    visibility: Mapped[StatusVisibility] = mapped_column(
        Enum(
            StatusVisibility,
            name="status_visibility",
            values_callable=lambda x: [e.value for e in x],
        ),
        default=StatusVisibility.FRIENDS_AND_GROUPS,
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    author: Mapped[User] = relationship("User", foreign_keys=[user_id])
    media_file: Mapped[MediaFile | None] = relationship("MediaFile")
    media_items: Mapped[list[StatusMedia]] = relationship(
        "StatusMedia",
        back_populates="status",
        cascade="all, delete-orphan",
    )
    viewers: Mapped[list[StatusViewer]] = relationship(
        "StatusViewer",
        back_populates="status",
        cascade="all, delete-orphan",
    )
    reactions: Mapped[list[StatusReaction]] = relationship(
        "StatusReaction",
        back_populates="status",
        cascade="all, delete-orphan",
    )
    replies: Mapped[list[StatusReply]] = relationship(
        "StatusReply",
        back_populates="status",
        cascade="all, delete-orphan",
    )


class StatusMedia(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "status_media"

    status_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("statuses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    media_type: Mapped[StatusMediaType] = mapped_column(
        Enum(
            StatusMediaType,
            name="status_media_type",
            values_callable=lambda x: [e.value for e in x],
            create_type=False,
        ),
        nullable=False,
    )
    url: Mapped[str] = mapped_column(String(1024), nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    media_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("media_files.id", ondelete="SET NULL"),
        nullable=True,
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    status: Mapped[Status] = relationship("Status", back_populates="media_items")


class StatusViewer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "status_viewers"
    __table_args__ = (
        UniqueConstraint("status_id", "viewer_id", name="uq_status_viewers_status_viewer"),
        Index("ix_status_viewers_status_viewed", "status_id", "viewed_at"),
    )

    status_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("statuses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    viewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    viewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    status: Mapped[Status] = relationship("Status", back_populates="viewers")
    viewer: Mapped[User] = relationship("User", foreign_keys=[viewer_id])


class StatusReaction(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "status_reactions"
    __table_args__ = (
        UniqueConstraint("status_id", "user_id", name="uq_status_reactions_status_user"),
    )

    status_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("statuses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    emoji: Mapped[str] = mapped_column(String(32), nullable=False)

    status: Mapped[Status] = relationship("Status", back_populates="reactions")
    user: Mapped[User] = relationship("User", foreign_keys=[user_id])


class StatusReply(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "status_replies"
    __table_args__ = (Index("ix_status_replies_status_created", "status_id", "created_at"),)

    status_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("statuses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)

    status: Mapped[Status] = relationship("Status", back_populates="replies")
    sender: Mapped[User] = relationship("User", foreign_keys=[sender_id])


class StatusMute(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Viewer muted an author's statuses."""

    __tablename__ = "status_mutes"
    __table_args__ = (
        UniqueConstraint("viewer_id", "author_id", name="uq_status_mutes_viewer_author"),
    )

    viewer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
