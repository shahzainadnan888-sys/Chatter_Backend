"""Status (Stories) API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile, status

from app.core.dependencies import CurrentUser
from app.status.dependencies import StatusSvc
from app.status.models import StatusMediaType, StatusVisibility
from app.status.schemas import (
    StatusCreateRequest,
    StatusDeleteResponse,
    StatusFeedResponse,
    StatusListResponse,
    StatusReactRequest,
    StatusReplyRequest,
    StatusReplyResponse,
    StatusResponse,
    StatusViewerResponse,
    StatusViewRequest,
)

router = APIRouter(prefix="/status", tags=["Status"])


@router.post(
    "",
    response_model=StatusResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a status (text or media)",
)
async def create_status(
    user: CurrentUser,
    service: StatusSvc,
    media_type: Annotated[StatusMediaType, Form()] = StatusMediaType.TEXT,
    caption: Annotated[str | None, Form()] = None,
    text: Annotated[str | None, Form()] = None,
    emoji: Annotated[str | None, Form()] = None,
    background_color: Annotated[str | None, Form()] = None,
    media_id: Annotated[UUID | None, Form()] = None,
    visibility: Annotated[StatusVisibility, Form()] = StatusVisibility.FRIENDS_AND_GROUPS,
    file: Annotated[UploadFile | None, File()] = None,
) -> StatusResponse:
    body = StatusCreateRequest(
        media_type=media_type,
        caption=caption,
        text=text,
        emoji=emoji,
        background_color=background_color,
        media_id=media_id,
        visibility=visibility,
    )
    return await service.create(user, body, file=file)


@router.post(
    "/json",
    response_model=StatusResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a status via JSON (media already uploaded)",
    include_in_schema=True,
)
async def create_status_json(
    body: StatusCreateRequest,
    user: CurrentUser,
    service: StatusSvc,
) -> StatusResponse:
    return await service.create(user, body)


@router.get("/me", response_model=StatusListResponse, summary="My active statuses")
async def my_statuses(user: CurrentUser, service: StatusSvc) -> StatusListResponse:
    return StatusListResponse(data=await service.my_statuses(user))


@router.get(
    "/feed",
    response_model=StatusFeedResponse,
    summary="Friends / shared-group status feed",
)
async def status_feed(user: CurrentUser, service: StatusSvc) -> StatusFeedResponse:
    return StatusFeedResponse(data=await service.feed(user))


@router.post("/view", summary="Mark a status as viewed")
async def mark_viewed(
    body: StatusViewRequest, user: CurrentUser, service: StatusSvc
) -> dict[str, bool]:
    await service.mark_viewed(body.status_id, user)
    return {"success": True}


@router.post("/react", response_model=StatusResponse, summary="React to a status")
async def react_status(
    body: StatusReactRequest, user: CurrentUser, service: StatusSvc
) -> StatusResponse:
    return await service.react(body.status_id, user, body.emoji)


@router.post(
    "/unreact",
    response_model=StatusResponse,
    summary="Remove your reaction from a status",
)
async def unreact_status(
    body: StatusViewRequest, user: CurrentUser, service: StatusSvc
) -> StatusResponse:
    return await service.unreact(body.status_id, user)


@router.post("/reply", response_model=StatusReplyResponse, summary="Reply to a status")
async def reply_status(
    body: StatusReplyRequest, user: CurrentUser, service: StatusSvc
) -> StatusReplyResponse:
    return await service.reply(body.status_id, user, body.message)


@router.get(
    "/viewers/{status_id}",
    response_model=list[StatusViewerResponse],
    summary="List viewers (owner only)",
)
async def status_viewers(
    status_id: UUID, user: CurrentUser, service: StatusSvc
) -> list[StatusViewerResponse]:
    return await service.viewers(status_id, user)


@router.post("/mute/{author_id}", summary="Mute an author's statuses")
async def mute_author(
    author_id: UUID, user: CurrentUser, service: StatusSvc
) -> dict[str, bool]:
    await service.mute(user, author_id)
    return {"success": True}


@router.post("/unmute/{author_id}", summary="Unmute an author's statuses")
async def unmute_author(
    author_id: UUID, user: CurrentUser, service: StatusSvc
) -> dict[str, bool]:
    await service.unmute(user, author_id)
    return {"success": True}


@router.get("/{status_id}", response_model=StatusResponse, summary="Get a single status")
async def get_status(
    status_id: UUID, user: CurrentUser, service: StatusSvc
) -> StatusResponse:
    return await service.get(status_id, user)


@router.delete(
    "/{status_id}",
    response_model=StatusDeleteResponse,
    summary="Delete own status",
)
async def delete_status(
    status_id: UUID, user: CurrentUser, service: StatusSvc
) -> StatusDeleteResponse:
    await service.delete(status_id, user)
    return StatusDeleteResponse()


@router.post(
    "/{status_id}/archive",
    response_model=StatusResponse,
    summary="Archive own status",
)
async def archive_status(
    status_id: UUID, user: CurrentUser, service: StatusSvc
) -> StatusResponse:
    return await service.archive(status_id, user)
