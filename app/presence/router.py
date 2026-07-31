"""Presence API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import CurrentUser
from app.presence.dependencies import get_presence_service
from app.presence.schemas import PresenceResponse, PresenceUpdateRequest
from app.presence.services import PresenceService

router = APIRouter(prefix="/presence", tags=["Presence"])
Service = Annotated[PresenceService, Depends(get_presence_service)]


@router.post("/online", response_model=PresenceResponse)
async def online(
    body: PresenceUpdateRequest, current_user: CurrentUser, service: Service
) -> dict:
    return await service.online(current_user, body.ttl_seconds)


@router.post("/offline", response_model=PresenceResponse)
async def offline(current_user: CurrentUser, service: Service) -> dict:
    return await service.offline(current_user)


@router.get("/status/{user_id}", response_model=PresenceResponse)
async def status(user_id: UUID, current_user: CurrentUser, service: Service) -> dict:
    return await service.status(user_id, current_user.id)
