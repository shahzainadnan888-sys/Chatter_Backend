"""Media request and response schemas."""

from datetime import datetime
from uuid import UUID

from app.media.models import MediaKind
from app.utils.schemas import ORMModel


class MediaFileResponse(ORMModel):
    id: UUID
    uploader_id: UUID
    kind: MediaKind
    public_id: str
    url: str
    resource_type: str
    format: str | None
    content_type: str | None
    original_filename: str | None
    bytes: int
    width: int | None
    height: int | None
    duration: float | None
    chat_id: UUID | None
    created_at: datetime
