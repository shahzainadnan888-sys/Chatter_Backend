"""Cloudinary media upload utilities."""

import asyncio
from enum import StrEnum
from typing import Any
from uuid import uuid4

import cloudinary
import cloudinary.uploader
from fastapi import UploadFile

from app.core.config import settings
from app.core.exceptions import ValidationError
from app.core.logging import get_logger

logger = get_logger(__name__)

cloudinary.config(
    cloud_name=settings.cloudinary_cloud_name,
    api_key=settings.cloudinary_api_key,
    api_secret=settings.cloudinary_api_secret,
    secure=True,
)


class MediaType(StrEnum):
    IMAGE = "image"
    VIDEO = "video"
    DOCUMENT = "document"
    VOICE = "voice"
    PROFILE = "profile"


RESOURCE_MAP = {
    MediaType.IMAGE: "image",
    MediaType.VIDEO: "video",
    MediaType.DOCUMENT: "raw",
    MediaType.VOICE: "video",  # Cloudinary stores audio under video resource type
    MediaType.PROFILE: "image",
}

FOLDER_MAP = {
    MediaType.IMAGE: "chatter/images",
    MediaType.VIDEO: "chatter/videos",
    MediaType.DOCUMENT: "chatter/documents",
    MediaType.VOICE: "chatter/voice",
    MediaType.PROFILE: "chatter/profiles",
}

ALLOWED_CONTENT_TYPES: dict[MediaType, set[str]] = {
    MediaType.IMAGE: {"image/jpeg", "image/png", "image/gif", "image/webp", "image/heic"},
    MediaType.VIDEO: {"video/mp4", "video/webm", "video/quicktime", "video/x-msvideo"},
    MediaType.DOCUMENT: {
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/plain",
        "application/zip",
    },
    MediaType.VOICE: {"audio/mpeg", "audio/mp4", "audio/ogg", "audio/wav", "audio/webm", "audio/aac"},
    MediaType.PROFILE: {"image/jpeg", "image/png", "image/webp"},
}


class CloudinaryService:
    async def upload(
        self,
        file: UploadFile,
        *,
        media_type: MediaType,
        user_id: str,
    ) -> dict[str, Any]:
        content_type = file.content_type or "application/octet-stream"
        allowed = ALLOWED_CONTENT_TYPES.get(media_type, set())
        if allowed and content_type not in allowed:
            raise ValidationError(
                f"Unsupported content type '{content_type}' for {media_type.value}",
                details={"allowed": sorted(allowed)},
            )

        data = await file.read()
        if len(data) > settings.max_upload_size_bytes:
            raise ValidationError(
                f"File exceeds maximum size of {settings.max_upload_size_mb}MB"
            )

        public_id = f"{FOLDER_MAP[media_type]}/{user_id}/{uuid4()}"
        resource_type = RESOURCE_MAP[media_type]

        try:
            # Cloudinary's SDK is synchronous. Keep it off the event loop so
            # async database connections remain healthy during network I/O.
            result = await asyncio.to_thread(
                cloudinary.uploader.upload,
                data,
                public_id=public_id,
                resource_type=resource_type,
                overwrite=False,
                filename_override=file.filename,
            )
        except Exception as exc:
            logger.error("cloudinary_upload_failed", error=str(exc), media_type=media_type)
            raise ValidationError("Failed to upload media") from exc

        return {
            "public_id": result["public_id"],
            "url": result.get("secure_url") or result.get("url"),
            "resource_type": result.get("resource_type", resource_type),
            "format": result.get("format"),
            "bytes": result.get("bytes", len(data)),
            "width": result.get("width"),
            "height": result.get("height"),
            "duration": result.get("duration"),
            "original_filename": file.filename,
            "content_type": content_type,
        }

    def delete(self, public_id: str, *, resource_type: str = "image") -> bool:
        try:
            result = cloudinary.uploader.destroy(public_id, resource_type=resource_type)
            return result.get("result") == "ok"
        except Exception as exc:
            logger.error("cloudinary_delete_failed", error=str(exc), public_id=public_id)
            return False


cloudinary_service = CloudinaryService()
