"""WebSocket event schemas."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class IncomingEvent(BaseModel):
    type: str = Field(min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


class WebSocketEvent(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    type: str
    sender_id: UUID | None = None
    room: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ErrorEvent(BaseModel):
    type: str = "error"
    payload: dict[str, Any]
