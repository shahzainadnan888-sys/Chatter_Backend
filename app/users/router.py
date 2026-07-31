"""User API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import CurrentUser
from app.users.dependencies import get_user_service
from app.users.schemas import (
    BlockRequest,
    FriendRequestCreate,
    FriendRequestResponse,
    ReportRequest,
    UserDetailResponse,
    UsernameUpdateRequest,
    UserPublicResponse,
)
from app.users.services import UserService
from app.utils.schemas import MessageResponse, PaginatedResponse

router = APIRouter(prefix="/users", tags=["Users"])
UserServiceDependency = Annotated[UserService, Depends(get_user_service)]


@router.get(
    "/me",
    response_model=UserDetailResponse,
    summary="Get the current user",
)
async def get_me(
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> UserDetailResponse:
    return UserDetailResponse(**await service.get_me(current_user))


@router.patch(
    "/me/username",
    response_model=UserDetailResponse,
    summary="Update the current user's username",
)
async def update_username(
    body: UsernameUpdateRequest,
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> UserDetailResponse:
    return UserDetailResponse(**await service.update_username(current_user, body.username))


@router.get(
    "/search",
    response_model=PaginatedResponse[UserPublicResponse],
    summary="Search users",
)
async def search_users(
    current_user: CurrentUser,
    service: UserServiceDependency,
    q: str = Query(..., min_length=2, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaginatedResponse[UserPublicResponse]:
    return PaginatedResponse[UserPublicResponse](
        **await service.search_users(q, current_user, page=page, page_size=page_size)
    )


@router.post(
    "/block",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Block a user",
)
async def block_user(
    body: BlockRequest,
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> MessageResponse:
    await service.block_user(current_user, body.user_id)
    return MessageResponse(message="User blocked successfully")


@router.delete(
    "/unblock",
    response_model=MessageResponse,
    summary="Unblock a user",
)
async def unblock_user(
    body: BlockRequest,
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> MessageResponse:
    await service.unblock_user(current_user, body.user_id)
    return MessageResponse(message="User unblocked successfully")


@router.get(
    "/blocked",
    response_model=PaginatedResponse[UserPublicResponse],
    summary="List blocked users",
)
async def list_blocked(
    current_user: CurrentUser,
    service: UserServiceDependency,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaginatedResponse[UserPublicResponse]:
    return PaginatedResponse[UserPublicResponse](
        **await service.list_blocked(current_user, page=page, page_size=page_size)
    )


@router.post(
    "/report",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report a user",
)
async def report_user(
    body: ReportRequest,
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> MessageResponse:
    await service.report_user(
        current_user,
        user_id=body.user_id,
        reason=body.reason,
        description=body.description,
    )
    return MessageResponse(message="Report submitted successfully")


@router.post(
    "/friends/request",
    response_model=FriendRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a friend request",
)
async def create_friend_request(
    body: FriendRequestCreate,
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> FriendRequestResponse:
    request = await service.create_friend_request(current_user, body.user_id)
    return FriendRequestResponse.model_validate(request)


@router.post(
    "/friends/accept",
    response_model=FriendRequestResponse,
    summary="Accept a friend request",
)
async def accept_friend_request(
    body: FriendRequestCreate,
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> FriendRequestResponse:
    request = await service.accept_friend_request(current_user, body.user_id)
    return FriendRequestResponse.model_validate(request)


@router.post(
    "/friends/reject",
    response_model=FriendRequestResponse,
    summary="Reject a friend request",
)
async def reject_friend_request(
    body: FriendRequestCreate,
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> FriendRequestResponse:
    request = await service.reject_friend_request(current_user, body.user_id)
    return FriendRequestResponse.model_validate(request)


@router.delete(
    "/friends/{friend_id}",
    response_model=MessageResponse,
    summary="Remove a friend",
)
async def remove_friend(
    friend_id: UUID,
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> MessageResponse:
    await service.remove_friend(current_user, friend_id)
    return MessageResponse(message="Friend removed successfully")


@router.get(
    "/friends",
    response_model=PaginatedResponse[UserPublicResponse],
    summary="List friends",
)
async def list_friends(
    current_user: CurrentUser,
    service: UserServiceDependency,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaginatedResponse[UserPublicResponse]:
    return PaginatedResponse[UserPublicResponse](
        **await service.list_friends(current_user, page=page, page_size=page_size)
    )


@router.get(
    "/friends/requests",
    response_model=PaginatedResponse[FriendRequestResponse],
    summary="List pending friend requests",
)
async def list_friend_requests(
    current_user: CurrentUser,
    service: UserServiceDependency,
    incoming: bool = Query(True, description="True for received, false for sent requests"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> PaginatedResponse[FriendRequestResponse]:
    return PaginatedResponse[FriendRequestResponse](
        **await service.list_friend_requests(
            current_user,
            incoming=incoming,
            page=page,
            page_size=page_size,
        )
    )


@router.get(
    "/{username}",
    response_model=UserPublicResponse,
    summary="Get a user by username",
)
async def get_user(
    username: str,
    current_user: CurrentUser,
    service: UserServiceDependency,
) -> UserPublicResponse:
    return UserPublicResponse(**await service.get_user(username, current_user))
