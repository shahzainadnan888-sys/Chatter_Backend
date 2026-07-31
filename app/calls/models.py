"""Call domain models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.calls.enums import CallEventType, CallStatus, CallType
from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.users.models import User


class Call(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "calls"
    __table_args__ = (
        Index("ix_calls_caller_id", "caller_id"),
        Index("ix_calls_receiver_id", "receiver_id"),
        Index("ix_calls_status", "status"),
        Index("ix_calls_created_at", "created_at"),
    )

    chat_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chats.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("groups.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # Legacy alias of caller_id — kept for existing clients/migrations.
    initiator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    caller_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    receiver_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )
    type: Mapped[CallType] = mapped_column(
        Enum(CallType, name="call_type", values_callable=lambda x: [e.value for e in x]),
        default=CallType.VOICE,
        nullable=False,
    )
    status: Mapped[CallStatus] = mapped_column(
        Enum(CallStatus, name="call_status", values_callable=lambda x: [e.value for e in x]),
        default=CallStatus.RINGING,
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ended_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    room_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    is_group_call: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    video_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    participants: Mapped[list[CallParticipant]] = relationship(
        "CallParticipant",
        back_populates="call",
        cascade="all, delete-orphan",
    )
    events: Mapped[list[CallEvent]] = relationship(
        "CallEvent",
        back_populates="call",
        cascade="all, delete-orphan",
        order_by="CallEvent.created_at",
    )
    initiator: Mapped[User] = relationship("User", foreign_keys=[initiator_id])
    caller: Mapped[User] = relationship("User", foreign_keys=[caller_id])
    receiver: Mapped[User | None] = relationship("User", foreign_keys=[receiver_id])


class CallParticipant(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "call_participants"

    call_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("calls.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_muted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_video_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_screen_sharing: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    call: Mapped[Call] = relationship("Call", back_populates="participants")
    user: Mapped[User] = relationship("User")


class CallEvent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "call_events"
    __table_args__ = (Index("ix_call_events_call_created", "call_id", "created_at"),)

    call_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("calls.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    event_type: Mapped[CallEventType] = mapped_column(
        Enum(
            CallEventType,
            name="call_event_type",
            values_callable=lambda x: [e.value for e in x],
        ),
        nullable=False,
    )
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    call: Mapped[Call] = relationship("Call", back_populates="events")
