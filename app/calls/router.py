"""Call HTTP API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from app.calls.dependencies import get_call_service
from app.calls.schemas import (
    ActiveCallResponse,
    CallActionRequest,
    CallDeleteResponse,
    CallResponse,
    IceServersResponse,
    StartCallRequest,
)
from app.calls.service import CallService
from app.core.dependencies import CurrentUser

router = APIRouter(prefix="/calls", tags=["Calls"])
Service = Annotated[CallService, Depends(get_call_service)]


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    forwarded = request.headers.get("x-forwarded-for")
    ip = (forwarded.split(",")[0].strip() if forwarded else None) or (
        request.client.host if request.client else None
    )
    device = request.headers.get("user-agent")
    return ip, device


@router.get(
    "/ice-servers",
    response_model=IceServersResponse,
    summary="Return STUN/TURN ICE server configuration",
)
async def ice_servers(user: CurrentUser, service: Service) -> IceServersResponse:
    return service.ice_servers()


@router.post(
    "/start",
    response_model=CallResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a one-to-one or legacy chat/group call",
)
async def start_call(
    body: StartCallRequest,
    request: Request,
    user: CurrentUser,
    service: Service,
) -> CallResponse:
    ip, device = _client_meta(request)
    return await service.start(body, user, ip=ip, device=device)


@router.post("/accept", response_model=CallResponse, summary="Accept a ringing call")
async def accept_call(
    body: CallActionRequest,
    request: Request,
    user: CurrentUser,
    service: Service,
) -> CallResponse:
    ip, device = _client_meta(request)
    return await service.accept(body.call_id, user, ip=ip, device=device)


@router.post("/reject", response_model=CallResponse, summary="Reject a ringing call")
async def reject_call(
    body: CallActionRequest, user: CurrentUser, service: Service
) -> CallResponse:
    return await service.reject(body.call_id, user, reason=body.reason)


@router.post("/cancel", response_model=CallResponse, summary="Cancel an outgoing ringing call")
async def cancel_call(
    body: CallActionRequest, user: CurrentUser, service: Service
) -> CallResponse:
    return await service.cancel(body.call_id, user, reason=body.reason)


@router.post("/end", response_model=CallResponse, summary="End an active call")
async def end_call(
    body: CallActionRequest, user: CurrentUser, service: Service
) -> CallResponse:
    return await service.end(body.call_id, user, reason=body.reason)


@router.post("/join", response_model=CallResponse, summary="Join a legacy chat/group call")
async def join_call(body: CallActionRequest, user: CurrentUser, service: Service) -> CallResponse:
    return await service.join(body.call_id, user)


@router.get("/history", response_model=list[CallResponse], summary="Call history for the current user")
async def call_history(
    user: CurrentUser,
    service: Service,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> list:
    items, _total = await service.history(user, page=page, page_size=page_size)
    return items


@router.get("/active", response_model=ActiveCallResponse, summary="Current live call if any")
async def active_call(user: CurrentUser, service: Service) -> ActiveCallResponse:
    call = await service.active(user)
    return ActiveCallResponse(call=call)


@router.get("/{call_id}", response_model=CallResponse, summary="Get a call by id")
async def get_call(call_id: UUID, user: CurrentUser, service: Service) -> CallResponse:
    return await service.get_call(call_id, user)


@router.delete(
    "/{call_id}",
    response_model=CallDeleteResponse,
    summary="End a live call or remove an ended call from the caller's active view",
)
async def delete_call(
    call_id: UUID, user: CurrentUser, service: Service
) -> CallDeleteResponse:
    await service.delete_call(call_id, user)
    return CallDeleteResponse()


@router.post("/mute", response_model=CallResponse, summary="Mute microphone for the current participant")
async def mute(body: CallActionRequest, user: CurrentUser, service: Service) -> CallResponse:
    return await service.set_muted(body.call_id, user, muted=True)


@router.post("/unmute", response_model=CallResponse, summary="Unmute microphone for the current participant")
async def unmute(body: CallActionRequest, user: CurrentUser, service: Service) -> CallResponse:
    return await service.set_muted(body.call_id, user, muted=False)


@router.post("/video/start", response_model=CallResponse, summary="Enable camera for the current participant")
async def start_video(body: CallActionRequest, user: CurrentUser, service: Service) -> CallResponse:
    return await service.set_video(body.call_id, user, enabled=True)


@router.post("/video/end", response_model=CallResponse, summary="Disable camera for the current participant")
async def end_video(body: CallActionRequest, user: CurrentUser, service: Service) -> CallResponse:
    return await service.set_video(body.call_id, user, enabled=False)
