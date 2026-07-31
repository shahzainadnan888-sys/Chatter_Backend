"""Server domain business logic."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.notifications.models import NotificationType
from app.servers.channels import voice_state as voice_state_store
from app.servers.constants.defaults import (
    DEFAULT_ANNOUNCEMENT_CHANNEL_NAME,
    DEFAULT_CATEGORY_NAME,
    DEFAULT_TEXT_CHANNEL_NAME,
    DEFAULT_VOICE_CATEGORY_NAME,
    DEFAULT_VOICE_CHANNEL_NAME,
    MESSAGE_PAGE_SIZE_DEFAULT,
    MESSAGE_PAGE_SIZE_MAX,
)
from app.servers.events.emitter import emit_channel_event, emit_server_event
from app.servers.mentions.parser import mentioned_user_ids, parse_mentions
from app.servers.models import (
    Server,
    ServerBan,
    ServerCategory,
    ServerChannel,
    ServerEmoji,
    ServerInvite,
    ServerMember,
    ServerMessage,
    ServerRole,
)
from app.servers.models.enums import (
    ADMIN_PERMISSIONS,
    ALL_PERMISSIONS,
    DEFAULT_MEMBER_PERMISSIONS,
    MODERATOR_PERMISSIONS,
    ChannelType,
    InviteType,
    MemberStatus,
    ServerPermission,
)
from app.servers.notifications.service import create_server_notification
from app.servers.permissions.checker import has_permission, is_owner, merge_permissions
from app.servers.repositories.server_repository import ServerRepository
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
    MessageReactionResponse,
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
    UserBrief,
    VoiceParticipantResponse,
    VoiceStateRequest,
)
from app.users.models import User

logger = get_logger(__name__)


class ServerService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ServerRepository(session)

    # ------------------------------------------------------------------ helpers
    def _user_brief(self, user: User, *, is_online: bool = False) -> UserBrief:
        profile = user.profile
        return UserBrief(
            id=user.id,
            username=user.username,
            display_name=profile.display_name if profile else None,
            avatar_url=profile.avatar_url if profile else None,
            is_online=is_online,
        )

    def _server_response(self, server: Server) -> ServerResponse:
        return ServerResponse.model_validate(server)

    def _category_response(self, category: ServerCategory) -> CategoryResponse:
        return CategoryResponse.model_validate(category)

    def _channel_response(
        self, channel: ServerChannel, *, unread_count: int = 0
    ) -> ChannelResponse:
        data = ChannelResponse.model_validate(channel)
        data.unread_count = unread_count
        return data

    def _role_response(self, role: ServerRole) -> RoleResponse:
        return RoleResponse.model_validate(role)

    def _invite_response(self, invite: ServerInvite) -> InviteResponse:
        data = InviteResponse.model_validate(invite)
        data.url = f"/invite/{invite.code}"
        return data

    def _member_response(
        self, member: ServerMember, *, permissions: set[str] | None = None
    ) -> MemberResponse:
        user = member.user
        if user is None:
            raise NotFoundError("Member user not found")
        role_ids = [UUID(str(r)) for r in (member.role_ids or [])]
        return MemberResponse(
            id=member.id,
            server_id=member.server_id,
            user=self._user_brief(user),
            nickname=member.nickname,
            status=member.status,
            joined_at=member.joined_at,
            muted_until=member.muted_until,
            timeout_until=member.timeout_until,
            role_ids=role_ids,
            permissions=sorted(permissions or set()),
        )

    def _reaction_summary(
        self, message: ServerMessage, viewer_id: UUID
    ) -> list[MessageReactionResponse]:
        counts: Counter[str] = Counter()
        mine: set[str] = set()
        for reaction in message.reactions or []:
            counts[reaction.emoji] += 1
            if reaction.user_id == viewer_id:
                mine.add(reaction.emoji)
        return [
            MessageReactionResponse(emoji=emoji, count=count, me=emoji in mine)
            for emoji, count in sorted(counts.items())
        ]

    def _message_response(
        self, message: ServerMessage, viewer_id: UUID
    ) -> MessageResponse:
        media_url = None
        if message.media is not None:
            media_url = getattr(message.media, "url", None)
        return MessageResponse(
            id=message.id,
            channel_id=message.channel_id,
            author=self._user_brief(message.author),
            content=None if message.is_deleted else message.content,
            media_id=None if message.is_deleted else message.media_id,
            media_url=None if message.is_deleted else media_url,
            reply_to_id=message.reply_to_id,
            is_edited=message.is_edited,
            edited_at=message.edited_at,
            is_pinned=message.is_pinned,
            mentions=None if message.is_deleted else message.mentions,
            reactions=self._reaction_summary(message, viewer_id),
            created_at=message.created_at,
        )

    async def _require_server(self, server_id: UUID) -> Server:
        server = await self.repo.get_server(server_id)
        if server is None:
            raise NotFoundError("Server not found")
        return server

    async def _require_member(
        self, server_id: UUID, user_id: UUID, *, allow_left: bool = False
    ) -> ServerMember:
        member = await self.repo.get_member(server_id, user_id)
        if member is None:
            raise ForbiddenError("You are not a member of this server")
        if member.status == MemberStatus.BANNED:
            raise ForbiddenError("You are banned from this server")
        if member.status == MemberStatus.LEFT and not allow_left:
            raise ForbiddenError("You are not a member of this server")
        if member.timeout_until and member.timeout_until > datetime.now(UTC):
            # Still a member, but timed out for send actions — checked separately
            pass
        return member

    async def _member_permissions(
        self, server: Server, member: ServerMember
    ) -> set[str]:
        if is_owner(server.owner_id, member.user_id):
            return set(ALL_PERMISSIONS)
        roles = await self.repo.list_roles(server.id)
        role_map = {str(r.id): r for r in roles}
        granted_lists: list[list[str]] = []
        for role in roles:
            if role.is_default:
                granted_lists.append(list(role.permissions or []))
        for rid in member.role_ids or []:
            role = role_map.get(str(rid))
            if role:
                granted_lists.append(list(role.permissions or []))
        if not granted_lists:
            granted_lists.append(list(DEFAULT_MEMBER_PERMISSIONS))
        return merge_permissions(granted_lists)

    async def _require_permission(
        self,
        server: Server,
        user: User,
        permission: ServerPermission,
    ) -> tuple[ServerMember, set[str]]:
        member = await self._require_member(server.id, user.id)
        perms = await self._member_permissions(server, member)
        if not has_permission(perms, permission):
            raise ForbiddenError(f"Missing permission: {permission.value}")
        return member, perms

    def _assert_not_timed_out(self, member: ServerMember) -> None:
        if member.timeout_until and member.timeout_until > datetime.now(UTC):
            raise ForbiddenError("You are timed out in this server")
        if member.muted_until and member.muted_until > datetime.now(UTC):
            raise ForbiddenError("You are muted in this server")

    def _validate_permissions(self, permissions: list[str]) -> list[str]:
        invalid = [p for p in permissions if p not in ALL_PERMISSIONS]
        if invalid:
            raise ValidationError(f"Invalid permissions: {', '.join(invalid)}")
        return sorted(set(permissions))

    # ------------------------------------------------------------------ servers
    async def create_server(
        self, user: User, body: ServerCreateRequest
    ) -> ServerSidebarResponse:
        server = Server(
            name=body.name.strip(),
            description=body.description,
            icon_url=body.icon_url,
            banner_url=body.banner_url,
            owner_id=user.id,
            invite_code=self.repo.new_invite_code(),
            member_count=1,
        )
        await self.repo.create_server(server)

        everyone = ServerRole(
            server_id=server.id,
            name="@everyone",
            position=0,
            permissions=sorted(DEFAULT_MEMBER_PERMISSIONS),
            is_default=True,
            is_mentionable=False,
            hoist=False,
        )
        admin = ServerRole(
            server_id=server.id,
            name="Admin",
            color="#ED4245",
            position=100,
            permissions=sorted(ADMIN_PERMISSIONS),
            is_default=False,
            is_mentionable=True,
            hoist=True,
        )
        moderator = ServerRole(
            server_id=server.id,
            name="Moderator",
            color="#57F287",
            position=50,
            permissions=sorted(MODERATOR_PERMISSIONS),
            is_default=False,
            is_mentionable=True,
            hoist=True,
        )
        self.session.add_all([everyone, admin, moderator])
        await self.session.flush()

        text_cat = ServerCategory(
            server_id=server.id, name=DEFAULT_CATEGORY_NAME, position=0
        )
        voice_cat = ServerCategory(
            server_id=server.id, name=DEFAULT_VOICE_CATEGORY_NAME, position=1
        )
        self.session.add_all([text_cat, voice_cat])
        await self.session.flush()

        general = ServerChannel(
            server_id=server.id,
            category_id=text_cat.id,
            name=DEFAULT_TEXT_CHANNEL_NAME,
            type=ChannelType.TEXT,
            position=0,
        )
        announcements = ServerChannel(
            server_id=server.id,
            category_id=text_cat.id,
            name=DEFAULT_ANNOUNCEMENT_CHANNEL_NAME,
            type=ChannelType.ANNOUNCEMENT,
            position=1,
        )
        voice = ServerChannel(
            server_id=server.id,
            category_id=voice_cat.id,
            name=DEFAULT_VOICE_CHANNEL_NAME,
            type=ChannelType.VOICE,
            position=0,
            bitrate=64000,
        )
        self.session.add_all([general, announcements, voice])

        member = ServerMember(
            server_id=server.id,
            user_id=user.id,
            status=MemberStatus.ACTIVE,
            joined_at=datetime.now(UTC),
            role_ids=[str(admin.id)],
        )
        await self.repo.add_member(member)

        permanent = ServerInvite(
            server_id=server.id,
            creator_id=user.id,
            code=server.invite_code,
            invite_type=InviteType.PERMANENT,
            max_uses=None,
            uses=0,
            expires_at=None,
            is_active=True,
        )
        await self.repo.create_invite(permanent)

        await self.session.commit()
        await emit_server_event(
            server.id,
            "server_created",
            sender_id=user.id,
            payload={"server": self._server_response(server).model_dump(mode="json")},
        )
        return await self.get_sidebar(server.id, user)

    async def list_servers(self, user: User) -> list[ServerListItem]:
        servers = await self.repo.list_user_servers(user.id)
        items: list[ServerListItem] = []
        for server in servers:
            unread = await self.repo.server_unread_total(server.id, user.id)
            items.append(
                ServerListItem(
                    server=self._server_response(server),
                    unread_count=unread,
                    is_owner=server.owner_id == user.id,
                )
            )
        return items

    async def get_server(self, server_id: UUID, user: User) -> ServerResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        return self._server_response(server)

    async def get_sidebar(
        self, server_id: UUID, user: User
    ) -> ServerSidebarResponse:
        server = await self._require_server(server_id)
        member = await self._require_member(server.id, user.id)
        perms = await self._member_permissions(server, member)
        categories = await self.repo.list_categories(server.id)
        channels = await self.repo.list_channels(server.id)
        roles = await self.repo.list_roles(server.id)
        channel_responses: list[ChannelResponse] = []
        for channel in channels:
            state = await self.repo.get_read_state(channel.id, user.id)
            unread = state.unread_count if state else 0
            channel_responses.append(self._channel_response(channel, unread_count=unread))
        members = await self.repo.list_members(server.id)
        online_count = 0  # presence enrichment is optional; clients use /ws/presence
        return ServerSidebarResponse(
            server=self._server_response(server),
            categories=[self._category_response(c) for c in categories],
            channels=channel_responses,
            roles=[self._role_response(r) for r in roles],
            online_count=online_count,
            my_permissions=sorted(perms),
        )

    async def update_server(
        self, server_id: UUID, user: User, body: ServerUpdateRequest
    ) -> ServerResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_SERVER)
        data = body.model_dump(exclude_unset=True)
        for key, value in data.items():
            setattr(server, key, value)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "server_updated",
            sender_id=user.id,
            payload={"server": self._server_response(server).model_dump(mode="json")},
        )
        return self._server_response(server)

    async def delete_server(self, server_id: UUID, user: User) -> SuccessResponse:
        server = await self._require_server(server_id)
        if not is_owner(server.owner_id, user.id):
            raise ForbiddenError("Only the server owner can delete the server")
        payload = {"server_id": str(server.id)}
        await self.repo.delete_server(server)
        await self.session.commit()
        await emit_server_event(
            server_id, "server_deleted", sender_id=user.id, payload=payload
        )
        return SuccessResponse(message="Server deleted")

    # ------------------------------------------------------------------ categories
    async def create_category(
        self, server_id: UUID, user: User, body: CategoryCreateRequest
    ) -> CategoryResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_CATEGORIES)
        categories = await self.repo.list_categories(server.id)
        position = body.position if body.position is not None else len(categories)
        category = ServerCategory(
            server_id=server.id, name=body.name.strip(), position=position
        )
        self.session.add(category)
        await self.session.commit()
        await self.session.refresh(category)
        await emit_server_event(
            server.id,
            "category_created",
            sender_id=user.id,
            payload={"category": self._category_response(category).model_dump(mode="json")},
        )
        return self._category_response(category)

    async def update_category(
        self,
        server_id: UUID,
        category_id: UUID,
        user: User,
        body: CategoryUpdateRequest,
    ) -> CategoryResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_CATEGORIES)
        category = await self.repo.get_category(category_id)
        if category is None or category.server_id != server.id:
            raise NotFoundError("Category not found")
        data = body.model_dump(exclude_unset=True)
        for key, value in data.items():
            setattr(category, key, value)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "category_updated",
            sender_id=user.id,
            payload={"category": self._category_response(category).model_dump(mode="json")},
        )
        return self._category_response(category)

    async def delete_category(
        self, server_id: UUID, category_id: UUID, user: User
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_CATEGORIES)
        category = await self.repo.get_category(category_id)
        if category is None or category.server_id != server.id:
            raise NotFoundError("Category not found")
        await self.session.delete(category)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "category_deleted",
            sender_id=user.id,
            payload={"category_id": str(category_id)},
        )
        return SuccessResponse(message="Category deleted")

    async def list_categories(
        self, server_id: UUID, user: User
    ) -> list[CategoryResponse]:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        categories = await self.repo.list_categories(server.id)
        return [self._category_response(c) for c in categories]

    # ------------------------------------------------------------------ channels
    async def create_channel(
        self, server_id: UUID, user: User, body: ChannelCreateRequest
    ) -> ChannelResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_CHANNELS)
        if body.category_id:
            category = await self.repo.get_category(body.category_id)
            if category is None or category.server_id != server.id:
                raise NotFoundError("Category not found")
        channels = await self.repo.list_channels(server.id)
        position = body.position if body.position is not None else len(channels)
        channel = ServerChannel(
            server_id=server.id,
            category_id=body.category_id,
            name=body.name,
            type=body.type,
            topic=body.topic,
            position=position,
            is_nsfw=body.is_nsfw,
            slowmode_seconds=body.slowmode_seconds,
            bitrate=body.bitrate,
            user_limit=body.user_limit,
        )
        self.session.add(channel)
        await self.session.commit()
        await self.session.refresh(channel)
        await emit_server_event(
            server.id,
            "channel_created",
            sender_id=user.id,
            payload={"channel": self._channel_response(channel).model_dump(mode="json")},
        )
        return self._channel_response(channel)

    async def update_channel(
        self,
        server_id: UUID,
        channel_id: UUID,
        user: User,
        body: ChannelUpdateRequest,
    ) -> ChannelResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_CHANNELS)
        channel = await self.repo.get_channel(channel_id)
        if channel is None or channel.server_id != server.id:
            raise NotFoundError("Channel not found")
        data = body.model_dump(exclude_unset=True)
        if "name" in data and data["name"]:
            data["name"] = data["name"].strip().lower().replace(" ", "-")
        if "category_id" in data and data["category_id"] is not None:
            category = await self.repo.get_category(data["category_id"])
            if category is None or category.server_id != server.id:
                raise NotFoundError("Category not found")
        for key, value in data.items():
            setattr(channel, key, value)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "channel_updated",
            sender_id=user.id,
            payload={"channel": self._channel_response(channel).model_dump(mode="json")},
        )
        return self._channel_response(channel)

    async def delete_channel(
        self, server_id: UUID, channel_id: UUID, user: User
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_CHANNELS)
        channel = await self.repo.get_channel(channel_id)
        if channel is None or channel.server_id != server.id:
            raise NotFoundError("Channel not found")
        await self.session.delete(channel)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "channel_deleted",
            sender_id=user.id,
            payload={"channel_id": str(channel_id)},
        )
        return SuccessResponse(message="Channel deleted")

    async def list_channels(
        self, server_id: UUID, user: User
    ) -> list[ChannelResponse]:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        channels = await self.repo.list_channels(server.id)
        out: list[ChannelResponse] = []
        for channel in channels:
            state = await self.repo.get_read_state(channel.id, user.id)
            out.append(
                self._channel_response(
                    channel, unread_count=state.unread_count if state else 0
                )
            )
        return out

    async def get_channel(
        self, server_id: UUID, channel_id: UUID, user: User
    ) -> ChannelResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        channel = await self.repo.get_channel(channel_id)
        if channel is None or channel.server_id != server.id:
            raise NotFoundError("Channel not found")
        state = await self.repo.get_read_state(channel.id, user.id)
        return self._channel_response(
            channel, unread_count=state.unread_count if state else 0
        )

    # ------------------------------------------------------------------ roles
    async def create_role(
        self, server_id: UUID, user: User, body: RoleCreateRequest
    ) -> RoleResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_ROLES)
        permissions = self._validate_permissions(body.permissions)
        roles = await self.repo.list_roles(server.id)
        position = body.position if body.position is not None else len(roles) + 1
        role = ServerRole(
            server_id=server.id,
            name=body.name.strip(),
            color=body.color,
            position=position,
            permissions=permissions,
            is_default=False,
            is_mentionable=body.is_mentionable,
            hoist=body.hoist,
        )
        self.session.add(role)
        await self.session.commit()
        await self.session.refresh(role)
        await emit_server_event(
            server.id,
            "role_updated",
            sender_id=user.id,
            payload={"role": self._role_response(role).model_dump(mode="json"), "action": "created"},
        )
        return self._role_response(role)

    async def update_role(
        self, server_id: UUID, role_id: UUID, user: User, body: RoleUpdateRequest
    ) -> RoleResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_ROLES)
        role = await self.repo.get_role(role_id)
        if role is None or role.server_id != server.id:
            raise NotFoundError("Role not found")
        data = body.model_dump(exclude_unset=True)
        if "permissions" in data and data["permissions"] is not None:
            data["permissions"] = self._validate_permissions(data["permissions"])
        for key, value in data.items():
            setattr(role, key, value)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "role_updated",
            sender_id=user.id,
            payload={"role": self._role_response(role).model_dump(mode="json"), "action": "updated"},
        )
        return self._role_response(role)

    async def delete_role(
        self, server_id: UUID, role_id: UUID, user: User
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_ROLES)
        role = await self.repo.get_role(role_id)
        if role is None or role.server_id != server.id:
            raise NotFoundError("Role not found")
        if role.is_default:
            raise ForbiddenError("Cannot delete the default @everyone role")
        await self.session.delete(role)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "role_updated",
            sender_id=user.id,
            payload={"role_id": str(role_id), "action": "deleted"},
        )
        return SuccessResponse(message="Role deleted")

    async def list_roles(self, server_id: UUID, user: User) -> list[RoleResponse]:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        roles = await self.repo.list_roles(server.id)
        return [self._role_response(r) for r in roles]

    async def list_permissions(self) -> list[dict[str, str]]:
        return [{"key": p.value, "name": p.name} for p in ServerPermission]

    # ------------------------------------------------------------------ members
    async def list_members(
        self, server_id: UUID, user: User
    ) -> list[MemberResponse]:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        members = await self.repo.list_members(server.id)
        out: list[MemberResponse] = []
        for member in members:
            perms = await self._member_permissions(server, member)
            out.append(self._member_response(member, permissions=perms))
        return out

    async def update_member(
        self,
        server_id: UUID,
        target_user_id: UUID,
        user: User,
        body: MemberUpdateRequest,
    ) -> MemberResponse:
        server = await self._require_server(server_id)
        actor = await self._require_member(server.id, user.id)
        target = await self._require_member(server.id, target_user_id)
        actor_perms = await self._member_permissions(server, actor)

        if body.nickname is not None:
            if target_user_id == user.id:
                if not has_permission(actor_perms, ServerPermission.CHANGE_NICKNAME):
                    raise ForbiddenError("Missing permission: change_nickname")
            elif not has_permission(actor_perms, ServerPermission.MANAGE_NICKNAMES):
                raise ForbiddenError("Missing permission: manage_nicknames")
            target.nickname = body.nickname

        if body.role_ids is not None:
            if not has_permission(actor_perms, ServerPermission.MANAGE_ROLES):
                raise ForbiddenError("Missing permission: manage_roles")
            roles = await self.repo.list_roles(server.id)
            valid = {r.id for r in roles if not r.is_default}
            for rid in body.role_ids:
                if rid not in valid:
                    raise ValidationError(f"Invalid role: {rid}")
            target.role_ids = [str(r) for r in body.role_ids]
            await create_server_notification(
                self.session,
                user_id=target_user_id,
                actor_id=user.id,
                ntype=NotificationType.SYSTEM,
                title="Role updated",
                body=f"Your roles were updated in {server.name}",
                data={"server_id": str(server.id), "role_ids": [str(r) for r in body.role_ids]},
            )

        await self.session.commit()
        await self.session.refresh(target)
        target = await self._require_member(server.id, target_user_id)
        perms = await self._member_permissions(server, target)
        await emit_server_event(
            server.id,
            "member_updated",
            sender_id=user.id,
            payload={"member": self._member_response(target, permissions=perms).model_dump(mode="json")},
        )
        return self._member_response(target, permissions=perms)

    async def leave_server(self, server_id: UUID, user: User) -> SuccessResponse:
        server = await self._require_server(server_id)
        if is_owner(server.owner_id, user.id):
            raise ForbiddenError("Owner cannot leave; transfer ownership or delete the server")
        member = await self._require_member(server.id, user.id)
        member.status = MemberStatus.LEFT
        server.member_count = max(0, server.member_count - 1)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "member_left",
            sender_id=user.id,
            payload={"user_id": str(user.id), "server_id": str(server.id)},
        )
        return SuccessResponse(message="Left server")

    async def kick_member(
        self,
        server_id: UUID,
        target_user_id: UUID,
        user: User,
        body: MemberModerationRequest,
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.KICK_MEMBERS)
        if is_owner(server.owner_id, target_user_id):
            raise ForbiddenError("Cannot kick the server owner")
        target = await self._require_member(server.id, target_user_id)
        target.status = MemberStatus.LEFT
        server.member_count = max(0, server.member_count - 1)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "member_left",
            sender_id=user.id,
            payload={
                "user_id": str(target_user_id),
                "server_id": str(server.id),
                "reason": body.reason,
                "kicked": True,
            },
        )
        return SuccessResponse(message="Member kicked")

    async def ban_member(
        self,
        server_id: UUID,
        target_user_id: UUID,
        user: User,
        body: MemberModerationRequest,
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.BAN_MEMBERS)
        if is_owner(server.owner_id, target_user_id):
            raise ForbiddenError("Cannot ban the server owner")
        target = await self.repo.get_member(server.id, target_user_id)
        if target and target.status not in {MemberStatus.LEFT, MemberStatus.BANNED}:
            server.member_count = max(0, server.member_count - 1)
        if target:
            target.status = MemberStatus.BANNED
        if not await self.repo.is_banned(server.id, target_user_id):
            await self.repo.add_ban(
                ServerBan(
                    server_id=server.id,
                    user_id=target_user_id,
                    banned_by=user.id,
                    reason=body.reason,
                )
            )
        await self.session.commit()
        await emit_server_event(
            server.id,
            "member_left",
            sender_id=user.id,
            payload={
                "user_id": str(target_user_id),
                "server_id": str(server.id),
                "banned": True,
                "reason": body.reason,
            },
        )
        return SuccessResponse(message="Member banned")

    async def unban_member(
        self, server_id: UUID, target_user_id: UUID, user: User
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.BAN_MEMBERS)
        removed = await self.repo.remove_ban(server.id, target_user_id)
        if not removed:
            raise NotFoundError("Ban not found")
        member = await self.repo.get_member(server.id, target_user_id)
        if member and member.status == MemberStatus.BANNED:
            member.status = MemberStatus.LEFT
        await self.session.commit()
        return SuccessResponse(message="Member unbanned")

    async def mute_member(
        self,
        server_id: UUID,
        target_user_id: UUID,
        user: User,
        body: MemberModerationRequest,
    ) -> MemberResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MUTE_MEMBERS)
        target = await self._require_member(server.id, target_user_id)
        minutes = body.duration_minutes or 60
        target.muted_until = datetime.now(UTC) + timedelta(minutes=minutes)
        target.status = MemberStatus.MUTED
        await self.session.commit()
        perms = await self._member_permissions(server, target)
        return self._member_response(target, permissions=perms)

    async def timeout_member(
        self,
        server_id: UUID,
        target_user_id: UUID,
        user: User,
        body: MemberModerationRequest,
    ) -> MemberResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.TIMEOUT_MEMBERS)
        target = await self._require_member(server.id, target_user_id)
        minutes = body.duration_minutes or 60
        target.timeout_until = datetime.now(UTC) + timedelta(minutes=minutes)
        target.status = MemberStatus.TIMEOUT
        await self.session.commit()
        perms = await self._member_permissions(server, target)
        return self._member_response(target, permissions=perms)

    # ------------------------------------------------------------------ invites
    async def create_invite(
        self, server_id: UUID, user: User, body: InviteCreateRequest
    ) -> InviteResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.CREATE_INVITE)
        expires_at = None
        if body.expires_in_hours:
            expires_at = datetime.now(UTC) + timedelta(hours=body.expires_in_hours)
            invite_type = InviteType.EXPIRING
        elif body.max_uses:
            invite_type = InviteType.LIMITED_USE
        else:
            invite_type = body.invite_type

        if body.channel_id:
            channel = await self.repo.get_channel(body.channel_id)
            if channel is None or channel.server_id != server.id:
                raise NotFoundError("Channel not found")

        invite = ServerInvite(
            server_id=server.id,
            creator_id=user.id,
            code=self.repo.new_invite_code(),
            invite_type=invite_type,
            max_uses=body.max_uses,
            uses=0,
            expires_at=expires_at,
            channel_id=body.channel_id,
            is_active=True,
        )
        await self.repo.create_invite(invite)
        await self.session.commit()
        return self._invite_response(invite)

    async def list_invites(
        self, server_id: UUID, user: User
    ) -> list[InviteResponse]:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_INVITES)
        invites = await self.repo.list_invites(server.id)
        return [self._invite_response(i) for i in invites]

    async def revoke_invite(
        self, server_id: UUID, invite_id: UUID, user: User
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_INVITES)
        invites = await self.repo.list_invites(server.id)
        invite = next((i for i in invites if i.id == invite_id), None)
        if invite is None:
            raise NotFoundError("Invite not found")
        invite.is_active = False
        await self.session.commit()
        return SuccessResponse(message="Invite revoked")

    async def join_by_invite(
        self, user: User, body: JoinInviteRequest
    ) -> ServerSidebarResponse:
        code = body.code.strip()
        invite = await self.repo.get_invite(code)
        server = None
        if invite is None:
            server = await self.repo.get_server_by_invite(code)
            if server is None:
                raise NotFoundError("Invite not found")
        else:
            server = await self._require_server(invite.server_id)
            if invite.expires_at and invite.expires_at <= datetime.now(UTC):
                invite.is_active = False
                await self.session.commit()
                raise ValidationError("Invite has expired")
            if invite.max_uses is not None and invite.uses >= invite.max_uses:
                invite.is_active = False
                await self.session.commit()
                raise ValidationError("Invite has reached max uses")

        if await self.repo.is_banned(server.id, user.id):
            raise ForbiddenError("You are banned from this server")

        member = await self.repo.get_member(server.id, user.id)
        if member and member.status not in {MemberStatus.LEFT, MemberStatus.BANNED}:
            return await self.get_sidebar(server.id, user)

        everyone = next(
            (r for r in await self.repo.list_roles(server.id) if r.is_default), None
        )
        if member is None:
            member = ServerMember(
                server_id=server.id,
                user_id=user.id,
                status=MemberStatus.ACTIVE,
                joined_at=datetime.now(UTC),
                role_ids=[str(everyone.id)] if everyone else [],
            )
            await self.repo.add_member(member)
            server.member_count += 1
        else:
            member.status = MemberStatus.ACTIVE
            member.joined_at = datetime.now(UTC)
            member.role_ids = [str(everyone.id)] if everyone else []
            server.member_count += 1

        if invite is not None:
            invite.uses += 1
            if invite.max_uses is not None and invite.uses >= invite.max_uses:
                invite.is_active = False

        await create_server_notification(
            self.session,
            user_id=server.owner_id,
            actor_id=user.id,
            ntype=NotificationType.SYSTEM,
            title="New member",
            body=f"{user.username} joined {server.name}",
            data={"server_id": str(server.id), "user_id": str(user.id)},
        )
        await self.session.commit()
        await emit_server_event(
            server.id,
            "member_joined",
            sender_id=user.id,
            payload={
                "user_id": str(user.id),
                "username": user.username,
                "server_id": str(server.id),
            },
        )
        return await self.get_sidebar(server.id, user)

    async def preview_invite(self, code: str) -> dict[str, Any]:
        invite = await self.repo.get_invite(code)
        server = None
        if invite:
            server = await self.repo.get_server(invite.server_id)
        else:
            server = await self.repo.get_server_by_invite(code)
        if server is None:
            raise NotFoundError("Invite not found")
        return {
            "code": code,
            "server": self._server_response(server).model_dump(mode="json"),
            "member_count": server.member_count,
        }

    # ------------------------------------------------------------------ messages
    async def _require_text_channel(
        self, server_id: UUID, channel_id: UUID
    ) -> ServerChannel:
        channel = await self.repo.get_channel(channel_id)
        if channel is None or channel.server_id != server_id:
            raise NotFoundError("Channel not found")
        return channel

    async def list_messages(
        self,
        server_id: UUID,
        channel_id: UUID,
        user: User,
        *,
        before: UUID | None = None,
        limit: int = MESSAGE_PAGE_SIZE_DEFAULT,
    ) -> list[MessageResponse]:
        server = await self._require_server(server_id)
        member, perms = await self._require_permission(
            server, user, ServerPermission.READ_MESSAGE_HISTORY
        )
        del member
        if not has_permission(perms, ServerPermission.VIEW_CHANNELS):
            raise ForbiddenError("Missing permission: view_channels")
        await self._require_text_channel(server_id, channel_id)
        limit = min(max(limit, 1), MESSAGE_PAGE_SIZE_MAX)
        messages = await self.repo.list_messages(channel_id, before=before, limit=limit)
        return [self._message_response(m, user.id) for m in messages]

    async def create_message(
        self,
        server_id: UUID,
        channel_id: UUID,
        user: User,
        body: MessageCreateRequest,
    ) -> MessageResponse:
        server = await self._require_server(server_id)
        member, perms = await self._require_permission(
            server, user, ServerPermission.SEND_MESSAGES
        )
        self._assert_not_timed_out(member)
        channel = await self._require_text_channel(server_id, channel_id)
        if channel.type == ChannelType.READ_ONLY and not has_permission(
            perms, ServerPermission.ADMINISTRATOR
        ):
            raise ForbiddenError("This channel is read-only")
        if channel.type == ChannelType.ANNOUNCEMENT and not has_permission(
            perms, ServerPermission.MANAGE_CHANNELS
        ):
            # allow send if manage_channels or administrator already covered
            if not has_permission(perms, ServerPermission.ADMINISTRATOR):
                raise ForbiddenError("Only staff can post in announcement channels")
        if not body.content and not body.media_id:
            raise ValidationError("Message requires content or media_id")
        if body.media_id and not has_permission(perms, ServerPermission.UPLOAD_FILES):
            raise ForbiddenError("Missing permission: upload_files")
        if body.reply_to_id:
            parent = await self.repo.get_message(body.reply_to_id)
            if parent is None or parent.channel_id != channel_id:
                raise NotFoundError("Reply target not found")

        members = await self.repo.list_members(server.id)
        roles = await self.repo.list_roles(server.id)
        mentions = parse_mentions(body.content, members=members, roles=roles)
        if (mentions.get("everyone") or mentions.get("here")) and not has_permission(
            perms, ServerPermission.MENTION_EVERYONE
        ):
            raise ForbiddenError("Missing permission: mention_everyone")

        message = ServerMessage(
            channel_id=channel_id,
            author_id=user.id,
            content=body.content,
            media_id=body.media_id,
            reply_to_id=body.reply_to_id,
            mentions=mentions,
        )
        await self.repo.create_message(message)

        # ensure author has a read state and bump others
        await self.repo.upsert_read_state(channel_id, user.id, message_id=message.id)
        for m in members:
            if m.user_id == user.id:
                continue
            state = await self.repo.get_read_state(channel_id, m.user_id)
            if state is None:
                from app.servers.models import ServerChannelReadState

                self.session.add(
                    ServerChannelReadState(
                        channel_id=channel_id,
                        user_id=m.user_id,
                        unread_count=1,
                    )
                )
            else:
                state.unread_count += 1

        targets = mentioned_user_ids(mentions, members=members) - {user.id}
        for uid in targets:
            await create_server_notification(
                self.session,
                user_id=uid,
                actor_id=user.id,
                ntype=NotificationType.MENTION,
                title=f"Mentioned in #{channel.name}",
                body=(body.content or "")[:200],
                data={
                    "server_id": str(server.id),
                    "channel_id": str(channel_id),
                    "message_id": str(message.id),
                },
            )
            await emit_server_event(
                server.id,
                "mention_created",
                sender_id=user.id,
                payload={
                    "user_id": str(uid),
                    "channel_id": str(channel_id),
                    "message_id": str(message.id),
                },
            )

        if channel.type == ChannelType.ANNOUNCEMENT:
            for m in members:
                if m.user_id == user.id:
                    continue
                await create_server_notification(
                    self.session,
                    user_id=m.user_id,
                    actor_id=user.id,
                    ntype=NotificationType.SYSTEM,
                    title=f"Announcement in {server.name}",
                    body=(body.content or "New announcement")[:200],
                    data={
                        "server_id": str(server.id),
                        "channel_id": str(channel_id),
                        "message_id": str(message.id),
                    },
                )

        await self.session.commit()
        message = await self.repo.get_message(message.id)
        assert message is not None
        response = self._message_response(message, user.id)
        await emit_channel_event(
            channel_id,
            "message_created",
            sender_id=user.id,
            payload={"message": response.model_dump(mode="json")},
            also_server_id=server.id,
        )
        return response

    async def update_message(
        self,
        server_id: UUID,
        channel_id: UUID,
        message_id: UUID,
        user: User,
        body: MessageUpdateRequest,
    ) -> MessageResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        await self._require_text_channel(server_id, channel_id)
        message = await self.repo.get_message(message_id)
        if message is None or message.channel_id != channel_id or message.is_deleted:
            raise NotFoundError("Message not found")
        if message.author_id != user.id:
            raise ForbiddenError("You can only edit your own messages")
        message.content = body.content.strip()
        message.is_edited = True
        message.edited_at = datetime.now(UTC)
        await self.session.commit()
        message = await self.repo.get_message(message_id)
        assert message is not None
        response = self._message_response(message, user.id)
        await emit_channel_event(
            channel_id,
            "message_updated",
            sender_id=user.id,
            payload={"message": response.model_dump(mode="json")},
            also_server_id=server.id,
        )
        return response

    async def delete_message(
        self,
        server_id: UUID,
        channel_id: UUID,
        message_id: UUID,
        user: User,
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        member = await self._require_member(server.id, user.id)
        perms = await self._member_permissions(server, member)
        await self._require_text_channel(server_id, channel_id)
        message = await self.repo.get_message(message_id)
        if message is None or message.channel_id != channel_id or message.is_deleted:
            raise NotFoundError("Message not found")
        if message.author_id != user.id and not has_permission(
            perms, ServerPermission.DELETE_MESSAGES
        ):
            raise ForbiddenError("Missing permission: delete_messages")
        message.is_deleted = True
        message.content = None
        await self.session.commit()
        await emit_channel_event(
            channel_id,
            "message_deleted",
            sender_id=user.id,
            payload={"message_id": str(message_id), "channel_id": str(channel_id)},
            also_server_id=server.id,
        )
        return SuccessResponse(message="Message deleted")

    async def pin_message(
        self,
        server_id: UUID,
        channel_id: UUID,
        message_id: UUID,
        user: User,
        *,
        pinned: bool = True,
    ) -> MessageResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.PIN_MESSAGES)
        await self._require_text_channel(server_id, channel_id)
        message = await self.repo.get_message(message_id)
        if message is None or message.channel_id != channel_id or message.is_deleted:
            raise NotFoundError("Message not found")
        message.is_pinned = pinned
        await self.session.commit()
        message = await self.repo.get_message(message_id)
        assert message is not None
        response = self._message_response(message, user.id)
        if pinned:
            members = await self.repo.list_members(server.id)
            for m in members:
                if m.user_id == user.id:
                    continue
                await create_server_notification(
                    self.session,
                    user_id=m.user_id,
                    actor_id=user.id,
                    ntype=NotificationType.SYSTEM,
                    title="Message pinned",
                    body=(message.content or "A message was pinned")[:200],
                    data={
                        "server_id": str(server.id),
                        "channel_id": str(channel_id),
                        "message_id": str(message_id),
                    },
                )
            await self.session.commit()
        await emit_channel_event(
            channel_id,
            "message_updated",
            sender_id=user.id,
            payload={"message": response.model_dump(mode="json"), "pinned": pinned},
            also_server_id=server.id,
        )
        return response

    async def add_reaction(
        self,
        server_id: UUID,
        channel_id: UUID,
        message_id: UUID,
        user: User,
        body: ReactionRequest,
    ) -> MessageResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        await self._require_text_channel(server_id, channel_id)
        message = await self.repo.get_message(message_id)
        if message is None or message.channel_id != channel_id or message.is_deleted:
            raise NotFoundError("Message not found")
        await self.repo.upsert_reaction(message_id, user.id, body.emoji)
        await self.session.commit()
        message = await self.repo.get_message(message_id)
        assert message is not None
        response = self._message_response(message, user.id)
        await emit_channel_event(
            channel_id,
            "reaction_added",
            sender_id=user.id,
            payload={
                "message_id": str(message_id),
                "emoji": body.emoji,
                "user_id": str(user.id),
            },
            also_server_id=server.id,
        )
        return response

    async def remove_reaction(
        self,
        server_id: UUID,
        channel_id: UUID,
        message_id: UUID,
        user: User,
        body: ReactionRequest,
    ) -> MessageResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        await self._require_text_channel(server_id, channel_id)
        deleted = await self.repo.delete_reaction(message_id, user.id, body.emoji)
        if not deleted:
            raise NotFoundError("Reaction not found")
        await self.session.commit()
        message = await self.repo.get_message(message_id)
        assert message is not None
        response = self._message_response(message, user.id)
        await emit_channel_event(
            channel_id,
            "reaction_removed",
            sender_id=user.id,
            payload={
                "message_id": str(message_id),
                "emoji": body.emoji,
                "user_id": str(user.id),
            },
            also_server_id=server.id,
        )
        return response

    async def mark_channel_read(
        self,
        server_id: UUID,
        channel_id: UUID,
        user: User,
        message_id: UUID | None = None,
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        await self._require_text_channel(server_id, channel_id)
        await self.repo.upsert_read_state(channel_id, user.id, message_id=message_id)
        await self.session.commit()
        await emit_server_event(
            server.id,
            "unread_updated",
            sender_id=user.id,
            payload={"channel_id": str(channel_id), "unread_count": 0},
        )
        return SuccessResponse(message="Channel marked as read")

    async def typing(
        self,
        server_id: UUID,
        channel_id: UUID,
        user: User,
        *,
        started: bool,
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        await self._require_text_channel(server_id, channel_id)
        await emit_channel_event(
            channel_id,
            "typing_started" if started else "typing_stopped",
            sender_id=user.id,
            payload={
                "channel_id": str(channel_id),
                "user_id": str(user.id),
                "username": user.username,
            },
            also_server_id=server.id,
        )
        return SuccessResponse(message="ok")

    # ------------------------------------------------------------------ voice / video
    async def join_voice(
        self,
        server_id: UUID,
        channel_id: UUID,
        user: User,
        body: VoiceStateRequest | None = None,
    ) -> VoiceParticipantResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.CONNECT_VOICE)
        channel = await self._require_text_channel(server_id, channel_id)
        if channel.type not in {ChannelType.VOICE, ChannelType.VIDEO, ChannelType.STAGE}:
            raise ValidationError("Channel is not a voice/video/stage channel")
        body = body or VoiceStateRequest()
        participants = await voice_state_store.list_participants(channel_id)
        if channel.user_limit and len(participants) >= channel.user_limit:
            raise ConflictError("Voice channel is full")
        state = await voice_state_store.join_channel(
            channel_id,
            user.id,
            muted=bool(body.muted),
            deafened=bool(body.deafened),
            camera_enabled=bool(body.camera_enabled),
            screen_sharing=bool(body.screen_sharing),
        )
        await emit_channel_event(
            channel_id,
            "voice_state_updated",
            sender_id=user.id,
            payload={"action": "join", "state": state},
            also_server_id=server.id,
        )
        return VoiceParticipantResponse(
            user=self._user_brief(user),
            muted=state["muted"],
            deafened=state["deafened"],
            camera_enabled=state["camera_enabled"],
            screen_sharing=state["screen_sharing"],
            joined_at=datetime.fromisoformat(state["joined_at"]),
        )

    async def leave_voice(
        self, server_id: UUID, channel_id: UUID, user: User
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        await voice_state_store.leave_channel(channel_id, user.id)
        await emit_channel_event(
            channel_id,
            "voice_state_updated",
            sender_id=user.id,
            payload={"action": "leave", "user_id": str(user.id)},
            also_server_id=server.id,
        )
        return SuccessResponse(message="Left voice channel")

    async def update_voice_state(
        self,
        server_id: UUID,
        channel_id: UUID,
        user: User,
        body: VoiceStateRequest,
    ) -> VoiceParticipantResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        state = await voice_state_store.update_state(
            channel_id,
            user.id,
            muted=body.muted,
            deafened=body.deafened,
            camera_enabled=body.camera_enabled,
            screen_sharing=body.screen_sharing,
        )
        if state is None:
            raise NotFoundError("Not connected to this voice channel")
        await emit_channel_event(
            channel_id,
            "voice_state_updated",
            sender_id=user.id,
            payload={"action": "update", "state": state},
            also_server_id=server.id,
        )
        return VoiceParticipantResponse(
            user=self._user_brief(user),
            muted=state["muted"],
            deafened=state["deafened"],
            camera_enabled=state["camera_enabled"],
            screen_sharing=state["screen_sharing"],
            joined_at=datetime.fromisoformat(state["joined_at"]),
        )

    async def list_voice_participants(
        self, server_id: UUID, channel_id: UUID, user: User
    ) -> list[VoiceParticipantResponse]:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        await self._require_text_channel(server_id, channel_id)
        rows = await voice_state_store.list_participants(channel_id)
        out: list[VoiceParticipantResponse] = []
        for row in rows:
            u = await self.repo.get_user(UUID(row["user_id"]))
            if u is None:
                continue
            out.append(
                VoiceParticipantResponse(
                    user=self._user_brief(u),
                    muted=row.get("muted", False),
                    deafened=row.get("deafened", False),
                    camera_enabled=row.get("camera_enabled", False),
                    screen_sharing=row.get("screen_sharing", False),
                    joined_at=datetime.fromisoformat(row["joined_at"]),
                )
            )
        return out

    # ------------------------------------------------------------------ search / mentions
    async def search(
        self, server_id: UUID, user: User, body: SearchRequest
    ) -> SearchResultResponse:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        q = body.q.strip()
        messages = await self.repo.search_messages(server.id, q, limit=body.limit)
        members = await self.repo.list_members(server.id)
        channels = await self.repo.list_channels(server.id)
        member_hits = [
            self._member_response(m, permissions=await self._member_permissions(server, m))
            for m in members
            if q.lower() in (m.user.username.lower() if m.user else "")
            or (
                m.nickname
                and q.lower() in m.nickname.lower()
            )
            or (
                m.user
                and m.user.profile
                and m.user.profile.display_name
                and q.lower() in m.user.profile.display_name.lower()
            )
        ][: body.limit]
        channel_hits = [
            self._channel_response(c)
            for c in channels
            if q.lower() in c.name.lower() or (c.topic and q.lower() in c.topic.lower())
        ][: body.limit]
        files = [
            {
                "message_id": str(m.id),
                "channel_id": str(m.channel_id),
                "media_id": str(m.media_id),
                "media_url": getattr(m.media, "url", None) if m.media else None,
            }
            for m in messages
            if m.media_id
        ][: body.limit]
        return SearchResultResponse(
            messages=[self._message_response(m, user.id) for m in messages],
            members=member_hits,
            channels=channel_hits,
            files=files,
        )

    # ------------------------------------------------------------------ emojis
    async def list_emojis(self, server_id: UUID, user: User) -> list[EmojiResponse]:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        result = await self.session.execute(
            select(ServerEmoji).where(ServerEmoji.server_id == server.id)
        )
        return [EmojiResponse.model_validate(e) for e in result.scalars().all()]

    async def create_emoji(
        self, server_id: UUID, user: User, body: EmojiCreateRequest
    ) -> EmojiResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_EMOJIS)
        emoji = ServerEmoji(
            server_id=server.id,
            name=body.name.strip().lower().replace(" ", "_"),
            image_url=body.image_url,
            created_by=user.id,
        )
        self.session.add(emoji)
        await self.session.commit()
        await self.session.refresh(emoji)
        return EmojiResponse.model_validate(emoji)

    async def delete_emoji(
        self, server_id: UUID, emoji_id: UUID, user: User
    ) -> SuccessResponse:
        server = await self._require_server(server_id)
        await self._require_permission(server, user, ServerPermission.MANAGE_EMOJIS)
        result = await self.session.execute(
            select(ServerEmoji).where(
                ServerEmoji.id == emoji_id, ServerEmoji.server_id == server.id
            )
        )
        emoji = result.scalar_one_or_none()
        if emoji is None:
            raise NotFoundError("Emoji not found")
        await self.session.delete(emoji)
        await self.session.commit()
        return SuccessResponse(message="Emoji deleted")

    async def mention_autocomplete(
        self, server_id: UUID, user: User, q: str, limit: int = 20
    ) -> list[MentionSuggestion]:
        server = await self._require_server(server_id)
        await self._require_member(server.id, user.id)
        q = (q or "").lstrip("@").lower()
        suggestions: list[MentionSuggestion] = []
        if not q or "everyone".startswith(q):
            suggestions.append(
                MentionSuggestion(
                    id=server.id, username="everyone", display_name="@everyone", type="everyone"
                )
            )
        if not q or "here".startswith(q):
            suggestions.append(
                MentionSuggestion(
                    id=server.id, username="here", display_name="@here", type="here"
                )
            )
        roles = await self.repo.list_roles(server.id)
        for role in roles:
            if role.is_mentionable and (not q or q in role.name.lower()):
                suggestions.append(
                    MentionSuggestion(
                        id=role.id,
                        username=role.name,
                        display_name=role.name,
                        type="role",
                    )
                )
        members = await self.repo.list_members(server.id)
        for member in members:
            if not member.user:
                continue
            uname = member.user.username.lower()
            dname = (
                member.user.profile.display_name.lower()
                if member.user.profile and member.user.profile.display_name
                else ""
            )
            if not q or q in uname or q in dname:
                suggestions.append(
                    MentionSuggestion(
                        id=member.user_id,
                        username=member.user.username,
                        display_name=(
                            member.user.profile.display_name if member.user.profile else None
                        ),
                        type="user",
                    )
                )
        return suggestions[:limit]
