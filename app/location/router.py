"""Live location API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import CurrentUser
from app.location.dependencies import get_location_service
from app.location.schemas import LiveLocationResponse, ShareLiveLocationRequest
from app.location.services import LocationService
from app.notifications.schemas import MutationCountResponse

router = APIRouter(prefix="/location", tags=["Location"])
Service = Annotated[LocationService, Depends(get_location_service)]


@router.post("/share-live", response_model=LiveLocationResponse)
async def share(
    body: ShareLiveLocationRequest, current_user: CurrentUser, service: Service
) -> LiveLocationResponse:
    return await service.share(current_user.id, body)


@router.post("/stop-sharing", response_model=MutationCountResponse)
async def stop(current_user: CurrentUser, service: Service) -> MutationCountResponse:
    return MutationCountResponse(updated=await service.stop(current_user.id))


@router.get("/{user_id}", response_model=LiveLocationResponse)
async def get_location(
    user_id: UUID, current_user: CurrentUser, service: Service
) -> LiveLocationResponse:
    return await service.get(user_id, current_user.id)
