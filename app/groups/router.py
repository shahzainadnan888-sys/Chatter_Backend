"""Group API routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import CurrentUser
from app.groups.dependencies import get_group_service
from app.groups.schemas import (
    AnnouncementCreateRequest,
    AnnouncementResponse,
    GroupActionRequest,
    GroupCreateRequest,
    GroupInviteRequest,
    GroupInviteResponse,
    GroupJoinRequest,
    GroupResponse,
    GroupUpdateRequest,
    MemberRoleRequest,
    PollCreateRequest,
    PollResponse,
    RemoveMemberRequest,
)
from app.groups.services import GroupService
from app.utils.schemas import MessageResponse

router = APIRouter(prefix="/groups", tags=["Groups"])
Service = Annotated[GroupService, Depends(get_group_service)]


@router.post("/", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
async def create_group(body: GroupCreateRequest, user: CurrentUser, service: Service):
    return await service.create(body, user)


@router.get("/", response_model=list[GroupResponse])
async def list_groups(
    user: CurrentUser,
    service: Service,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
):
    return await service.list(user, page=page, page_size=page_size)


@router.post("/join", response_model=GroupResponse)
async def join_group(body: GroupJoinRequest, user: CurrentUser, service: Service):
    return await service.join(body.invite_code, user)


@router.post("/leave", response_model=MessageResponse)
async def leave_group(body: GroupActionRequest, user: CurrentUser, service: Service):
    await service.leave(body.group_id, user)
    return MessageResponse(message="Left group successfully")


@router.post("/invite", response_model=GroupInviteResponse, status_code=status.HTTP_201_CREATED)
async def invite_member(body: GroupInviteRequest, user: CurrentUser, service: Service):
    return await service.invite(body, user)


@router.post("/remove-member", response_model=MessageResponse)
async def remove_member(body: RemoveMemberRequest, user: CurrentUser, service: Service):
    await service.remove_member(body.group_id, body.user_id, user)
    return MessageResponse(message="Member removed")


@router.patch("/member-role", response_model=MessageResponse)
async def update_member_role(body: MemberRoleRequest, user: CurrentUser, service: Service):
    await service.set_role(body.group_id, body.user_id, body.role, user)
    return MessageResponse(message="Member role updated")


@router.post(
    "/announcement",
    response_model=AnnouncementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_announcement(
    body: AnnouncementCreateRequest, user: CurrentUser, service: Service
):
    return await service.announcement(body, user)


@router.post("/poll", response_model=PollResponse, status_code=status.HTTP_201_CREATED)
async def create_poll(body: PollCreateRequest, user: CurrentUser, service: Service):
    return await service.poll(body, user)


@router.get("/{group_id}", response_model=GroupResponse)
async def get_group(group_id: UUID, user: CurrentUser, service: Service):
    return await service.get(group_id, user)


@router.patch("/{group_id}", response_model=GroupResponse)
async def update_group(
    group_id: UUID, body: GroupUpdateRequest, user: CurrentUser, service: Service
):
    return await service.update(group_id, body, user)


@router.delete("/{group_id}", response_model=MessageResponse)
async def delete_group(group_id: UUID, user: CurrentUser, service: Service):
    await service.delete(group_id, user)
    return MessageResponse(message="Group deleted")
