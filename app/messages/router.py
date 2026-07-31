"""Message API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import CurrentUser
from app.messages.dependencies import get_message_service
from app.messages.schemas import (
    DeliveredRequest,
    EditMessageRequest,
    ForwardRequest,
    MessageIdRequest,
    MessageResponse,
    PinRequest,
    ReactRequest,
    ReadRequest,
    ReplyRequest,
    SeenByResponse,
    SendMessageRequest,
)
from app.messages.services import MessageService
from app.utils.schemas import MessageResponse as ActionResponse
from app.utils.schemas import PaginatedResponse

router = APIRouter(prefix="/messages", tags=["Messages"])
MessageServiceDependency = Annotated[MessageService, Depends(get_message_service)]


@router.post("/", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def send_message(
    body: SendMessageRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> dict:
    return await service.send_message(
        current_user=current_user,
        chat_id=body.chat_id,
        content=body.content,
        message_type=body.type,
        media_id=body.media_id,
        reply_to_id=body.reply_to_id,
    )


@router.post("/delete-for-everyone", response_model=ActionResponse)
async def delete_for_everyone(
    body: MessageIdRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> ActionResponse:
    await service.delete_for_everyone(message_id=body.message_id, user_id=current_user.id)
    return ActionResponse(message="Message deleted for everyone")


@router.post("/reply", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def reply(
    body: ReplyRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> dict:
    return await service.reply(
        current_user=current_user,
        chat_id=body.chat_id,
        reply_to_id=body.reply_to_id,
        content=body.content,
        message_type=body.type,
        media_id=body.media_id,
    )


@router.post("/forward", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
async def forward(
    body: ForwardRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> dict:
    return await service.forward(
        current_user=current_user,
        message_id=body.message_id,
        target_chat_id=body.target_chat_id,
    )


@router.post("/react", response_model=MessageResponse)
async def react(
    body: ReactRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> dict:
    return await service.react(
        message_id=body.message_id,
        user_id=current_user.id,
        emoji=body.emoji,
    )


@router.delete("/react", response_model=ActionResponse)
async def remove_reaction(
    body: ReactRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> ActionResponse:
    await service.remove_reaction(
        message_id=body.message_id,
        user_id=current_user.id,
        emoji=body.emoji,
    )
    return ActionResponse(message="Reaction removed")


@router.post("/pin", response_model=MessageResponse)
async def pin(
    body: PinRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> dict:
    return await service.set_pinned(
        message_id=body.message_id,
        user_id=current_user.id,
        value=True,
    )


@router.delete("/pin", response_model=MessageResponse)
async def unpin(
    body: PinRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> dict:
    return await service.set_pinned(
        message_id=body.message_id,
        user_id=current_user.id,
        value=False,
    )


@router.post("/read", response_model=ActionResponse)
async def mark_read(
    body: ReadRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> ActionResponse:
    await service.mark_read(message_id=body.message_id, user_id=current_user.id)
    return ActionResponse(message="Messages marked as read")


@router.post("/delivered", response_model=ActionResponse)
async def mark_delivered(
    body: DeliveredRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> ActionResponse:
    await service.mark_delivered(message_id=body.message_id, user_id=current_user.id)
    return ActionResponse(message="Messages marked as delivered")


@router.get("/seen-by/{message_id}", response_model=list[SeenByResponse])
async def seen_by(
    message_id: UUID,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> list[dict]:
    return await service.seen_by(message_id=message_id, user_id=current_user.id)


@router.get("/{chat_id}", response_model=PaginatedResponse[MessageResponse])
async def list_messages(
    chat_id: UUID,
    current_user: CurrentUser,
    service: MessageServiceDependency,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
) -> dict:
    return await service.list_messages(
        chat_id=chat_id,
        user_id=current_user.id,
        page=page,
        page_size=page_size,
    )


@router.patch("/{message_id}", response_model=MessageResponse)
async def edit_message(
    message_id: UUID,
    body: EditMessageRequest,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> dict:
    return await service.edit_message(
        message_id=message_id,
        user_id=current_user.id,
        content=body.content,
    )


@router.delete("/{message_id}", response_model=ActionResponse)
async def delete_for_me(
    message_id: UUID,
    current_user: CurrentUser,
    service: MessageServiceDependency,
) -> ActionResponse:
    await service.delete_for_me(message_id=message_id, user_id=current_user.id)
    return ActionResponse(message="Message deleted for you")
