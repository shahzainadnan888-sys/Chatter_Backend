"""Presence schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class PresenceUpdateRequest(BaseModel):
    ttl_seconds: int = Field(default=90, ge=30, le=600)


class PresenceResponse(BaseModel):
    user_id: UUID
    is_online: bool
    last_seen_at: datetime | None = None
    hidden: bool = False
