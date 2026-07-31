"""Media API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, status

from app.core.dependencies import CurrentUser
from app.media.dependencies import get_media_service
from app.media.schemas import MediaFileResponse
from app.media.services import MediaService
from app.utils.cloudinary import MediaType
from app.utils.schemas import MessageResponse

router = APIRouter(prefix="/media", tags=["Media"])
Service = Annotated[MediaService, Depends(get_media_service)]


async def _upload(file: UploadFile, media_type: MediaType, user: CurrentUser, service: Service):
    return await service.upload(file=file, media_type=media_type, user=user)


@router.post("/upload-image", response_model=MediaFileResponse, status_code=status.HTTP_201_CREATED)
async def upload_image(file: Annotated[UploadFile, File()], user: CurrentUser, service: Service):
    return await _upload(file, MediaType.IMAGE, user, service)


@router.post("/upload-video", response_model=MediaFileResponse, status_code=status.HTTP_201_CREATED)
async def upload_video(file: Annotated[UploadFile, File()], user: CurrentUser, service: Service):
    return await _upload(file, MediaType.VIDEO, user, service)


@router.post("/upload-document", response_model=MediaFileResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(file: Annotated[UploadFile, File()], user: CurrentUser, service: Service):
    return await _upload(file, MediaType.DOCUMENT, user, service)


@router.post("/upload-voice", response_model=MediaFileResponse, status_code=status.HTTP_201_CREATED)
async def upload_voice(file: Annotated[UploadFile, File()], user: CurrentUser, service: Service):
    return await _upload(file, MediaType.VOICE, user, service)


@router.get("/{file_id}", response_model=MediaFileResponse)
async def get_media(file_id: UUID, user: CurrentUser, service: Service):
    return await service.get(file_id=file_id, user=user)


@router.delete("/{file_id}", response_model=MessageResponse)
async def delete_media(file_id: UUID, user: CurrentUser, service: Service):
    await service.delete(file_id=file_id, user=user)
    return MessageResponse(message="Media file deleted")
