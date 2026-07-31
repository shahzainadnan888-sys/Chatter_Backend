"""Live location schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.utils.schemas import ORMModel


class ShareLiveLocationRequest(BaseModel):
    chat_id: UUID | None = None
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy: float | None = Field(default=None, ge=0)
    heading: float | None = Field(default=None, ge=0, le=360)
    speed: float | None = Field(default=None, ge=0)
    duration_minutes: int = Field(default=60, ge=1)


class LiveLocationResponse(ORMModel):
    id: UUID
    user_id: UUID
    chat_id: UUID | None
    latitude: float
    longitude: float
    accuracy: float | None
    heading: float | None
    speed: float | None
    is_active: bool
    started_at: datetime
    expires_at: datetime
    last_updated_at: datetime
