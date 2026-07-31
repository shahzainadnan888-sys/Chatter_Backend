"""Profile API routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile

from app.core.dependencies import CurrentUser
from app.profiles.dependencies import get_profile_service
from app.profiles.schemas import (
    ProfileDetailResponse,
    ProfilePublicResponse,
    ProfileUpdateRequest,
)
from app.profiles.services import ProfileService

router = APIRouter(prefix="/profiles", tags=["Profiles"])
ProfileServiceDependency = Annotated[ProfileService, Depends(get_profile_service)]


@router.get(
    "/me",
    response_model=ProfileDetailResponse,
    summary="Get the current user's profile",
)
async def get_my_profile(
    current_user: CurrentUser,
    service: ProfileServiceDependency,
) -> ProfileDetailResponse:
    return ProfileDetailResponse(**await service.get_me(current_user))


@router.patch(
    "/me",
    response_model=ProfileDetailResponse,
    summary="Update the current user's profile",
)
async def update_my_profile(
    body: ProfileUpdateRequest,
    current_user: CurrentUser,
    service: ProfileServiceDependency,
) -> ProfileDetailResponse:
    return ProfileDetailResponse(**await service.update_profile(current_user, body))


@router.post(
    "/me/avatar",
    response_model=ProfileDetailResponse,
    summary="Upload the current user's avatar",
)
async def upload_avatar(
    file: Annotated[UploadFile, File(description="JPEG, PNG, or WebP profile image")],
    current_user: CurrentUser,
    service: ProfileServiceDependency,
) -> ProfileDetailResponse:
    return ProfileDetailResponse(**await service.upload_avatar(current_user, file))


@router.delete(
    "/me/avatar",
    response_model=ProfileDetailResponse,
    summary="Delete the current user's avatar",
)
async def delete_avatar(
    current_user: CurrentUser,
    service: ProfileServiceDependency,
) -> ProfileDetailResponse:
    return ProfileDetailResponse(**await service.delete_avatar(current_user))


@router.get(
    "/{username}",
    response_model=ProfilePublicResponse,
    summary="Get a profile by username",
)
async def get_profile(
    username: str,
    current_user: CurrentUser,
    service: ProfileServiceDependency,
) -> ProfilePublicResponse:
    return ProfilePublicResponse(**await service.get_profile(username, current_user))
