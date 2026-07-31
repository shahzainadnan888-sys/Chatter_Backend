"""Chat API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.chats.dependencies import get_chat_service
from app.chats.schemas import (
    ChatActionRequest,
    ChatListItem,
    ChatResponse,
    CreateChatRequest,
)
from app.chats.services import ChatService
from app.core.dependencies import CurrentUser
from app.utils.schemas import MessageResponse, PaginatedResponse

router = APIRouter(prefix="/chats", tags=["Chats"])
ChatServiceDependency = Annotated[ChatService, Depends(get_chat_service)]


@router.get("/", response_model=PaginatedResponse[ChatListItem])
async def list_chats(
    current_user: CurrentUser,
    service: ChatServiceDependency,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    archived: bool = Query(default=False),
) -> dict:
    return await service.list_chats(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        archived=archived,
    )


@router.post("/", response_model=ChatResponse, status_code=status.HTTP_201_CREATED)
async def create_chat(
    body: CreateChatRequest,
    current_user: CurrentUser,
    service: ChatServiceDependency,
) -> dict:
    return await service.create_direct_chat(
        current_user=current_user,
        participant_username=body.participant_username,
        title=body.title,
    )


@router.post("/archive", response_model=MessageResponse)
async def archive_chat(
    body: ChatActionRequest,
    current_user: CurrentUser,
    service: ChatServiceDependency,
) -> MessageResponse:
    await service.set_archived(chat_id=body.chat_id, user_id=current_user.id, value=True)
    return MessageResponse(message="Chat archived")


@router.post("/unarchive", response_model=MessageResponse)
async def unarchive_chat(
    body: ChatActionRequest,
    current_user: CurrentUser,
    service: ChatServiceDependency,
) -> MessageResponse:
    await service.set_archived(chat_id=body.chat_id, user_id=current_user.id, value=False)
    return MessageResponse(message="Chat unarchived")


@router.post("/favorite", response_model=MessageResponse)
async def favorite_chat(
    body: ChatActionRequest,
    current_user: CurrentUser,
    service: ChatServiceDependency,
) -> MessageResponse:
    await service.set_favorite(chat_id=body.chat_id, user_id=current_user.id, value=True)
    return MessageResponse(message="Chat added to favorites")


@router.post("/unfavorite", response_model=MessageResponse)
async def unfavorite_chat(
    body: ChatActionRequest,
    current_user: CurrentUser,
    service: ChatServiceDependency,
) -> MessageResponse:
    await service.set_favorite(chat_id=body.chat_id, user_id=current_user.id, value=False)
    return MessageResponse(message="Chat removed from favorites")


@router.post("/mute", response_model=MessageResponse)
async def mute_chat(
    body: ChatActionRequest,
    current_user: CurrentUser,
    service: ChatServiceDependency,
) -> MessageResponse:
    await service.set_muted(chat_id=body.chat_id, user_id=current_user.id, value=True)
    return MessageResponse(message="Chat muted")


@router.post("/unmute", response_model=MessageResponse)
async def unmute_chat(
    body: ChatActionRequest,
    current_user: CurrentUser,
    service: ChatServiceDependency,
) -> MessageResponse:
    await service.set_muted(chat_id=body.chat_id, user_id=current_user.id, value=False)
    return MessageResponse(message="Chat unmuted")


@router.get("/{chat_id}", response_model=ChatResponse)
async def get_chat(
    chat_id: UUID,
    current_user: CurrentUser,
    service: ChatServiceDependency,
) -> dict:
    return await service.get_chat(chat_id=chat_id, user_id=current_user.id)


@router.delete("/{chat_id}", response_model=MessageResponse)
async def leave_chat(
    chat_id: UUID,
    current_user: CurrentUser,
    service: ChatServiceDependency,
) -> MessageResponse:
    await service.leave_chat(chat_id=chat_id, user_id=current_user.id)
    return MessageResponse(message="Chat removed")
