"""Validated local-disk storage for profile avatar images."""

import asyncio
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.core.config import settings
from app.core.exceptions import ValidationError

_MIME_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def _matches_signature(data: bytes, content_type: str) -> bool:
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


class LocalAvatarService:
    @property
    def avatar_dir(self) -> Path:
        return Path(settings.local_upload_dir).resolve() / "avatars"

    async def upload(self, file: UploadFile, *, user_id: str) -> dict[str, str]:
        content_type = file.content_type or ""
        extension = _MIME_EXTENSIONS.get(content_type)
        if extension is None:
            raise ValidationError("Choose a JPEG, PNG, or WebP profile image.")

        data = await file.read(settings.max_upload_size_bytes + 1)
        if len(data) > settings.max_upload_size_bytes:
            raise ValidationError(
                f"File exceeds maximum size of {settings.max_upload_size_mb}MB"
            )
        if not data or not _matches_signature(data, content_type):
            raise ValidationError("The uploaded file is not a valid image.")

        filename = f"{user_id}-{uuid4().hex}{extension}"
        relative_path = Path("avatars") / filename
        destination = self.avatar_dir / filename
        await asyncio.to_thread(destination.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(destination.write_bytes, data)

        public_id = f"local:{relative_path.as_posix()}"
        url = (
            f"{settings.public_base_url.rstrip('/')}"
            f"/uploads/{relative_path.as_posix()}"
        )
        return {"public_id": public_id, "url": url}

    async def delete(self, public_id: str | None) -> None:
        if not public_id or not public_id.startswith("local:avatars/"):
            return
        filename = Path(public_id.removeprefix("local:")).name
        path = self.avatar_dir / filename

        def remove() -> None:
            path.unlink(missing_ok=True)

        await asyncio.to_thread(remove)


local_avatar_service = LocalAvatarService()
