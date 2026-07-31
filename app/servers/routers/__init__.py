"""Servers HTTP API."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.core.dependencies import CurrentUser
from app.servers.dependencies import ServerSvc
from app.servers.schemas import (
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
    ChannelCreateRequest,
    ChannelResponse,
    ChannelUpdateRequest,
    EmojiCreateRequest,
    EmojiResponse,
    InviteCreateRequest,
    InviteResponse,
    JoinInviteRequest,
    MemberModerationRequest,
    MemberResponse,
    MemberUpdateRequest,
    MentionSuggestion,
    MessageCreateRequest,
    MessageResponse,
    MessageUpdateRequest,
    ReactionRequest,
    RoleCreateRequest,
    RoleResponse,
    RoleUpdateRequest,
    SearchRequest,
    SearchResultResponse,
    ServerCreateRequest,
    ServerListItem,
    ServerResponse,
    ServerSidebarResponse,
    ServerUpdateRequest,
    SuccessResponse,
    VoiceParticipantResponse,
    VoiceStateRequest,
)

router = APIRouter(prefix="/servers", tags=["Servers"])


# ------------------------------------------------------------------ servers
@router.post(
    "",
    response_model=ServerSidebarResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a server",
)
async def create_server(
    body: ServerCreateRequest, user: CurrentUser, service: ServerSvc
) -> ServerSidebarResponse:
    return await service.create_server(user, body)


@router.get("", response_model=list[ServerListItem], summary="List my servers")
async def list_servers(user: CurrentUser, service: ServerSvc) -> list[ServerListItem]:
    return await service.list_servers(user)


@router.post(
    "/join",
    response_model=ServerSidebarResponse,
    summary="Join a server via invite code",
)
async def join_server(
    body: JoinInviteRequest, user: CurrentUser, service: ServerSvc
) -> ServerSidebarResponse:
    return await service.join_by_invite(user, body)


@router.get(
    "/invites/{code}",
    summary="Preview a server invite (auth required)",
)
async def preview_invite(
    code: str, user: CurrentUser, service: ServerSvc
) -> dict:
    _ = user
    return await service.preview_invite(code)


@router.get("/permissions", summary="List all permission keys")
async def list_permissions(user: CurrentUser, service: ServerSvc) -> list[dict[str, str]]:
    _ = user
    return await service.list_permissions()


@router.get("/{server_id}", response_model=ServerResponse, summary="Get server")
async def get_server(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> ServerResponse:
    return await service.get_server(server_id, user)


@router.get(
    "/{server_id}/sidebar",
    response_model=ServerSidebarResponse,
    summary="Discord-style sidebar payload",
)
async def get_sidebar(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> ServerSidebarResponse:
    return await service.get_sidebar(server_id, user)


@router.patch(
    "/{server_id}",
    response_model=ServerResponse,
    summary="Update server settings",
)
async def update_server(
    server_id: UUID,
    body: ServerUpdateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> ServerResponse:
    return await service.update_server(server_id, user, body)


@router.delete(
    "/{server_id}",
    response_model=SuccessResponse,
    summary="Delete server (owner only)",
)
async def delete_server(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> SuccessResponse:
    return await service.delete_server(server_id, user)


@router.post(
    "/{server_id}/leave",
    response_model=SuccessResponse,
    summary="Leave server",
)
async def leave_server(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> SuccessResponse:
    return await service.leave_server(server_id, user)


# ------------------------------------------------------------------ categories
@router.get(
    "/{server_id}/categories",
    response_model=list[CategoryResponse],
    summary="List categories",
)
async def list_categories(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> list[CategoryResponse]:
    return await service.list_categories(server_id, user)


@router.post(
    "/{server_id}/categories",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create category",
)
async def create_category(
    server_id: UUID,
    body: CategoryCreateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> CategoryResponse:
    return await service.create_category(server_id, user, body)


@router.patch(
    "/{server_id}/categories/{category_id}",
    response_model=CategoryResponse,
    summary="Update category",
)
async def update_category(
    server_id: UUID,
    category_id: UUID,
    body: CategoryUpdateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> CategoryResponse:
    return await service.update_category(server_id, category_id, user, body)


@router.delete(
    "/{server_id}/categories/{category_id}",
    response_model=SuccessResponse,
    summary="Delete category",
)
async def delete_category(
    server_id: UUID,
    category_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.delete_category(server_id, category_id, user)


# ------------------------------------------------------------------ channels
@router.get(
    "/{server_id}/channels",
    response_model=list[ChannelResponse],
    summary="List channels",
)
async def list_channels(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> list[ChannelResponse]:
    return await service.list_channels(server_id, user)


@router.post(
    "/{server_id}/channels",
    response_model=ChannelResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create channel",
)
async def create_channel(
    server_id: UUID,
    body: ChannelCreateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> ChannelResponse:
    return await service.create_channel(server_id, user, body)


@router.get(
    "/{server_id}/channels/{channel_id}",
    response_model=ChannelResponse,
    summary="Get channel",
)
async def get_channel(
    server_id: UUID,
    channel_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> ChannelResponse:
    return await service.get_channel(server_id, channel_id, user)


@router.patch(
    "/{server_id}/channels/{channel_id}",
    response_model=ChannelResponse,
    summary="Update channel",
)
async def update_channel(
    server_id: UUID,
    channel_id: UUID,
    body: ChannelUpdateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> ChannelResponse:
    return await service.update_channel(server_id, channel_id, user, body)


@router.delete(
    "/{server_id}/channels/{channel_id}",
    response_model=SuccessResponse,
    summary="Delete channel",
)
async def delete_channel(
    server_id: UUID,
    channel_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.delete_channel(server_id, channel_id, user)


@router.post(
    "/{server_id}/channels/{channel_id}/read",
    response_model=SuccessResponse,
    summary="Mark channel as read",
)
async def mark_read(
    server_id: UUID,
    channel_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
    message_id: Annotated[UUID | None, Query()] = None,
) -> SuccessResponse:
    return await service.mark_channel_read(server_id, channel_id, user, message_id)


@router.post(
    "/{server_id}/channels/{channel_id}/typing",
    response_model=SuccessResponse,
    summary="Emit typing started",
)
async def typing_start(
    server_id: UUID,
    channel_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.typing(server_id, channel_id, user, started=True)


@router.delete(
    "/{server_id}/channels/{channel_id}/typing",
    response_model=SuccessResponse,
    summary="Emit typing stopped",
)
async def typing_stop(
    server_id: UUID,
    channel_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.typing(server_id, channel_id, user, started=False)


# ------------------------------------------------------------------ messages
@router.get(
    "/{server_id}/channels/{channel_id}/messages",
    response_model=list[MessageResponse],
    summary="List channel messages (infinite scroll)",
)
async def list_messages(
    server_id: UUID,
    channel_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
    before: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[MessageResponse]:
    return await service.list_messages(
        server_id, channel_id, user, before=before, limit=limit
    )


@router.post(
    "/{server_id}/channels/{channel_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a channel message",
)
async def create_message(
    server_id: UUID,
    channel_id: UUID,
    body: MessageCreateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> MessageResponse:
    return await service.create_message(server_id, channel_id, user, body)


@router.patch(
    "/{server_id}/channels/{channel_id}/messages/{message_id}",
    response_model=MessageResponse,
    summary="Edit a message",
)
async def update_message(
    server_id: UUID,
    channel_id: UUID,
    message_id: UUID,
    body: MessageUpdateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> MessageResponse:
    return await service.update_message(server_id, channel_id, message_id, user, body)


@router.delete(
    "/{server_id}/channels/{channel_id}/messages/{message_id}",
    response_model=SuccessResponse,
    summary="Delete a message",
)
async def delete_message(
    server_id: UUID,
    channel_id: UUID,
    message_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.delete_message(server_id, channel_id, message_id, user)


@router.post(
    "/{server_id}/channels/{channel_id}/messages/{message_id}/pin",
    response_model=MessageResponse,
    summary="Pin a message",
)
async def pin_message(
    server_id: UUID,
    channel_id: UUID,
    message_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> MessageResponse:
    return await service.pin_message(server_id, channel_id, message_id, user, pinned=True)


@router.delete(
    "/{server_id}/channels/{channel_id}/messages/{message_id}/pin",
    response_model=MessageResponse,
    summary="Unpin a message",
)
async def unpin_message(
    server_id: UUID,
    channel_id: UUID,
    message_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> MessageResponse:
    return await service.pin_message(server_id, channel_id, message_id, user, pinned=False)


@router.post(
    "/{server_id}/channels/{channel_id}/messages/{message_id}/reactions",
    response_model=MessageResponse,
    summary="Add reaction",
)
async def add_reaction(
    server_id: UUID,
    channel_id: UUID,
    message_id: UUID,
    body: ReactionRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> MessageResponse:
    return await service.add_reaction(server_id, channel_id, message_id, user, body)


@router.delete(
    "/{server_id}/channels/{channel_id}/messages/{message_id}/reactions",
    response_model=MessageResponse,
    summary="Remove reaction",
)
async def remove_reaction(
    server_id: UUID,
    channel_id: UUID,
    message_id: UUID,
    body: ReactionRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> MessageResponse:
    return await service.remove_reaction(server_id, channel_id, message_id, user, body)


# ------------------------------------------------------------------ voice / video
@router.get(
    "/{server_id}/channels/{channel_id}/voice",
    response_model=list[VoiceParticipantResponse],
    summary="List voice/video participants",
)
async def list_voice(
    server_id: UUID,
    channel_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> list[VoiceParticipantResponse]:
    return await service.list_voice_participants(server_id, channel_id, user)


@router.post(
    "/{server_id}/channels/{channel_id}/voice/join",
    response_model=VoiceParticipantResponse,
    summary="Join voice/video channel",
)
async def join_voice(
    server_id: UUID,
    channel_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
    body: VoiceStateRequest | None = None,
) -> VoiceParticipantResponse:
    return await service.join_voice(server_id, channel_id, user, body)


@router.post(
    "/{server_id}/channels/{channel_id}/voice/leave",
    response_model=SuccessResponse,
    summary="Leave voice/video channel",
)
async def leave_voice(
    server_id: UUID,
    channel_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.leave_voice(server_id, channel_id, user)


@router.patch(
    "/{server_id}/channels/{channel_id}/voice/state",
    response_model=VoiceParticipantResponse,
    summary="Update mute/deafen/camera/screen state",
)
async def update_voice(
    server_id: UUID,
    channel_id: UUID,
    body: VoiceStateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> VoiceParticipantResponse:
    return await service.update_voice_state(server_id, channel_id, user, body)


# ------------------------------------------------------------------ roles
@router.get(
    "/{server_id}/roles",
    response_model=list[RoleResponse],
    summary="List roles",
)
async def list_roles(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> list[RoleResponse]:
    return await service.list_roles(server_id, user)


@router.post(
    "/{server_id}/roles",
    response_model=RoleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create role",
)
async def create_role(
    server_id: UUID,
    body: RoleCreateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> RoleResponse:
    return await service.create_role(server_id, user, body)


@router.patch(
    "/{server_id}/roles/{role_id}",
    response_model=RoleResponse,
    summary="Update role",
)
async def update_role(
    server_id: UUID,
    role_id: UUID,
    body: RoleUpdateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> RoleResponse:
    return await service.update_role(server_id, role_id, user, body)


@router.delete(
    "/{server_id}/roles/{role_id}",
    response_model=SuccessResponse,
    summary="Delete role",
)
async def delete_role(
    server_id: UUID,
    role_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.delete_role(server_id, role_id, user)


# ------------------------------------------------------------------ members
@router.get(
    "/{server_id}/members",
    response_model=list[MemberResponse],
    summary="List members",
)
async def list_members(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> list[MemberResponse]:
    return await service.list_members(server_id, user)


@router.patch(
    "/{server_id}/members/{user_id}",
    response_model=MemberResponse,
    summary="Update member nickname/roles",
)
async def update_member(
    server_id: UUID,
    user_id: UUID,
    body: MemberUpdateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> MemberResponse:
    return await service.update_member(server_id, user_id, user, body)


@router.post(
    "/{server_id}/members/{user_id}/kick",
    response_model=SuccessResponse,
    summary="Kick member",
)
async def kick_member(
    server_id: UUID,
    user_id: UUID,
    body: MemberModerationRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.kick_member(server_id, user_id, user, body)


@router.post(
    "/{server_id}/members/{user_id}/ban",
    response_model=SuccessResponse,
    summary="Ban member",
)
async def ban_member(
    server_id: UUID,
    user_id: UUID,
    body: MemberModerationRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.ban_member(server_id, user_id, user, body)


@router.post(
    "/{server_id}/members/{user_id}/unban",
    response_model=SuccessResponse,
    summary="Unban member",
)
async def unban_member(
    server_id: UUID,
    user_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.unban_member(server_id, user_id, user)


@router.post(
    "/{server_id}/members/{user_id}/mute",
    response_model=MemberResponse,
    summary="Mute member",
)
async def mute_member(
    server_id: UUID,
    user_id: UUID,
    body: MemberModerationRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> MemberResponse:
    return await service.mute_member(server_id, user_id, user, body)


@router.post(
    "/{server_id}/members/{user_id}/timeout",
    response_model=MemberResponse,
    summary="Timeout member",
)
async def timeout_member(
    server_id: UUID,
    user_id: UUID,
    body: MemberModerationRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> MemberResponse:
    return await service.timeout_member(server_id, user_id, user, body)


# ------------------------------------------------------------------ invites
@router.get(
    "/{server_id}/invites",
    response_model=list[InviteResponse],
    summary="List invites",
)
async def list_invites(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> list[InviteResponse]:
    return await service.list_invites(server_id, user)


@router.post(
    "/{server_id}/invites",
    response_model=InviteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create invite",
)
async def create_invite(
    server_id: UUID,
    body: InviteCreateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> InviteResponse:
    return await service.create_invite(server_id, user, body)


@router.delete(
    "/{server_id}/invites/{invite_id}",
    response_model=SuccessResponse,
    summary="Revoke invite",
)
async def revoke_invite(
    server_id: UUID,
    invite_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.revoke_invite(server_id, invite_id, user)


# ------------------------------------------------------------------ emojis
@router.get(
    "/{server_id}/emojis",
    response_model=list[EmojiResponse],
    summary="List server emojis",
)
async def list_emojis(
    server_id: UUID, user: CurrentUser, service: ServerSvc
) -> list[EmojiResponse]:
    return await service.list_emojis(server_id, user)


@router.post(
    "/{server_id}/emojis",
    response_model=EmojiResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create server emoji",
)
async def create_emoji(
    server_id: UUID,
    body: EmojiCreateRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> EmojiResponse:
    return await service.create_emoji(server_id, user, body)


@router.delete(
    "/{server_id}/emojis/{emoji_id}",
    response_model=SuccessResponse,
    summary="Delete server emoji",
)
async def delete_emoji(
    server_id: UUID,
    emoji_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
) -> SuccessResponse:
    return await service.delete_emoji(server_id, emoji_id, user)


# ------------------------------------------------------------------ search / mentions
@router.post(
    "/{server_id}/search",
    response_model=SearchResultResponse,
    summary="Search messages, members, channels, files",
)
async def search_server(
    server_id: UUID,
    body: SearchRequest,
    user: CurrentUser,
    service: ServerSvc,
) -> SearchResultResponse:
    return await service.search(server_id, user, body)


@router.get(
    "/{server_id}/mentions/autocomplete",
    response_model=list[MentionSuggestion],
    summary="Autocomplete @mentions",
)
async def mention_autocomplete(
    server_id: UUID,
    user: CurrentUser,
    service: ServerSvc,
    q: Annotated[str, Query(max_length=100)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[MentionSuggestion]:
    return await service.mention_autocomplete(server_id, user, q, limit)
