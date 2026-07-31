"""Server data access."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.servers.constants.defaults import INVITE_CODE_LENGTH
from app.servers.models import (
    Server,
    ServerBan,
    ServerCategory,
    ServerChannel,
    ServerChannelReadState,
    ServerInvite,
    ServerMember,
    ServerMessage,
    ServerMessageReaction,
    ServerRole,
)
from app.servers.models.enums import MemberStatus
from app.users.models import User


def _invite_code() -> str:
    return secrets.token_urlsafe(INVITE_CODE_LENGTH)[:INVITE_CODE_LENGTH]


class ServerRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # servers
    async def create_server(self, server: Server) -> Server:
        self.session.add(server)
        await self.session.flush()
        return server

    async def get_server(self, server_id: UUID, *, lock: bool = False) -> Server | None:
        q = select(Server).where(Server.id == server_id)
        if lock:
            q = q.with_for_update()
        return (await self.session.execute(q)).scalar_one_or_none()

    async def get_server_by_invite(self, code: str) -> Server | None:
        return (
            await self.session.execute(select(Server).where(Server.invite_code == code))
        ).scalar_one_or_none()

    async def list_user_servers(self, user_id: UUID) -> list[Server]:
        result = await self.session.execute(
            select(Server)
            .join(ServerMember, ServerMember.server_id == Server.id)
            .where(
                ServerMember.user_id == user_id,
                ServerMember.status != MemberStatus.LEFT,
                ServerMember.status != MemberStatus.BANNED,
            )
            .order_by(Server.name)
        )
        return list(result.scalars().unique().all())

    async def delete_server(self, server: Server) -> None:
        await self.session.delete(server)

    # members
    async def get_member(self, server_id: UUID, user_id: UUID) -> ServerMember | None:
        return (
            await self.session.execute(
                select(ServerMember)
                .where(
                    ServerMember.server_id == server_id,
                    ServerMember.user_id == user_id,
                )
                .options(selectinload(ServerMember.user).selectinload(User.profile))
            )
        ).scalar_one_or_none()

    async def list_members(self, server_id: UUID) -> list[ServerMember]:
        result = await self.session.execute(
            select(ServerMember)
            .where(
                ServerMember.server_id == server_id,
                ServerMember.status != MemberStatus.LEFT,
                ServerMember.status != MemberStatus.BANNED,
            )
            .options(selectinload(ServerMember.user).selectinload(User.profile))
            .order_by(ServerMember.joined_at)
        )
        return list(result.scalars().unique().all())

    async def add_member(self, member: ServerMember) -> ServerMember:
        self.session.add(member)
        await self.session.flush()
        return member

    # roles / categories / channels
    async def list_roles(self, server_id: UUID) -> list[ServerRole]:
        result = await self.session.execute(
            select(ServerRole)
            .where(ServerRole.server_id == server_id)
            .order_by(ServerRole.position.desc(), ServerRole.created_at)
        )
        return list(result.scalars().all())

    async def get_role(self, role_id: UUID) -> ServerRole | None:
        return (
            await self.session.execute(select(ServerRole).where(ServerRole.id == role_id))
        ).scalar_one_or_none()

    async def list_categories(self, server_id: UUID) -> list[ServerCategory]:
        result = await self.session.execute(
            select(ServerCategory)
            .where(ServerCategory.server_id == server_id)
            .order_by(ServerCategory.position, ServerCategory.created_at)
        )
        return list(result.scalars().all())

    async def get_category(self, category_id: UUID) -> ServerCategory | None:
        return (
            await self.session.execute(
                select(ServerCategory).where(ServerCategory.id == category_id)
            )
        ).scalar_one_or_none()

    async def list_channels(self, server_id: UUID) -> list[ServerChannel]:
        result = await self.session.execute(
            select(ServerChannel)
            .where(ServerChannel.server_id == server_id)
            .order_by(ServerChannel.position, ServerChannel.created_at)
        )
        return list(result.scalars().all())

    async def get_channel(self, channel_id: UUID) -> ServerChannel | None:
        return (
            await self.session.execute(
                select(ServerChannel).where(ServerChannel.id == channel_id)
            )
        ).scalar_one_or_none()

    # invites
    async def create_invite(self, invite: ServerInvite) -> ServerInvite:
        if not invite.code:
            invite.code = _invite_code()
        self.session.add(invite)
        await self.session.flush()
        return invite

    async def get_invite(self, code: str) -> ServerInvite | None:
        return (
            await self.session.execute(
                select(ServerInvite).where(ServerInvite.code == code, ServerInvite.is_active.is_(True))
            )
        ).scalar_one_or_none()

    async def list_invites(self, server_id: UUID) -> list[ServerInvite]:
        result = await self.session.execute(
            select(ServerInvite)
            .where(ServerInvite.server_id == server_id)
            .order_by(ServerInvite.created_at.desc())
        )
        return list(result.scalars().all())

    # bans
    async def is_banned(self, server_id: UUID, user_id: UUID) -> bool:
        return bool(
            await self.session.scalar(
                select(
                    exists().where(
                        ServerBan.server_id == server_id, ServerBan.user_id == user_id
                    )
                )
            )
        )

    async def add_ban(self, ban: ServerBan) -> ServerBan:
        self.session.add(ban)
        await self.session.flush()
        return ban

    async def remove_ban(self, server_id: UUID, user_id: UUID) -> int:
        result = await self.session.execute(
            delete(ServerBan).where(
                ServerBan.server_id == server_id, ServerBan.user_id == user_id
            )
        )
        return int(result.rowcount or 0)

    # messages
    async def create_message(self, message: ServerMessage) -> ServerMessage:
        self.session.add(message)
        await self.session.flush()
        return message

    async def get_message(self, message_id: UUID) -> ServerMessage | None:
        return (
            await self.session.execute(
                select(ServerMessage)
                .where(ServerMessage.id == message_id)
                .options(
                    selectinload(ServerMessage.author).selectinload(User.profile),
                    selectinload(ServerMessage.media),
                    selectinload(ServerMessage.reactions),
                )
            )
        ).scalar_one_or_none()

    async def list_messages(
        self,
        channel_id: UUID,
        *,
        before: UUID | None,
        limit: int,
    ) -> list[ServerMessage]:
        filters = [
            ServerMessage.channel_id == channel_id,
            ServerMessage.is_deleted.is_(False),
        ]
        if before:
            pivot = await self.get_message(before)
            if pivot:
                filters.append(ServerMessage.created_at < pivot.created_at)
        result = await self.session.execute(
            select(ServerMessage)
            .where(*filters)
            .options(
                selectinload(ServerMessage.author).selectinload(User.profile),
                selectinload(ServerMessage.media),
                selectinload(ServerMessage.reactions),
            )
            .order_by(ServerMessage.created_at.desc())
            .limit(limit)
        )
        rows = list(result.scalars().unique().all())
        rows.reverse()
        return rows

    async def search_messages(
        self, server_id: UUID, query: str, *, limit: int
    ) -> list[ServerMessage]:
        pattern = f"%{query}%"
        result = await self.session.execute(
            select(ServerMessage)
            .join(ServerChannel, ServerChannel.id == ServerMessage.channel_id)
            .where(
                ServerChannel.server_id == server_id,
                ServerMessage.is_deleted.is_(False),
                ServerMessage.content.ilike(pattern),
            )
            .options(
                selectinload(ServerMessage.author).selectinload(User.profile),
                selectinload(ServerMessage.media),
                selectinload(ServerMessage.reactions),
            )
            .order_by(ServerMessage.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().unique().all())

    async def upsert_reaction(
        self, message_id: UUID, user_id: UUID, emoji: str
    ) -> ServerMessageReaction:
        existing = (
            await self.session.execute(
                select(ServerMessageReaction).where(
                    ServerMessageReaction.message_id == message_id,
                    ServerMessageReaction.user_id == user_id,
                    ServerMessageReaction.emoji == emoji,
                )
            )
        ).scalar_one_or_none()
        if existing:
            return existing
        reaction = ServerMessageReaction(
            message_id=message_id, user_id=user_id, emoji=emoji
        )
        self.session.add(reaction)
        await self.session.flush()
        return reaction

    async def delete_reaction(self, message_id: UUID, user_id: UUID, emoji: str) -> int:
        result = await self.session.execute(
            delete(ServerMessageReaction).where(
                ServerMessageReaction.message_id == message_id,
                ServerMessageReaction.user_id == user_id,
                ServerMessageReaction.emoji == emoji,
            )
        )
        return int(result.rowcount or 0)

    async def get_read_state(
        self, channel_id: UUID, user_id: UUID
    ) -> ServerChannelReadState | None:
        return (
            await self.session.execute(
                select(ServerChannelReadState).where(
                    ServerChannelReadState.channel_id == channel_id,
                    ServerChannelReadState.user_id == user_id,
                )
            )
        ).scalar_one_or_none()

    async def upsert_read_state(
        self,
        channel_id: UUID,
        user_id: UUID,
        *,
        message_id: UUID | None,
    ) -> ServerChannelReadState:
        state = await self.get_read_state(channel_id, user_id)
        now = datetime.now(UTC)
        if state is None:
            state = ServerChannelReadState(
                channel_id=channel_id,
                user_id=user_id,
                last_read_message_id=message_id,
                last_read_at=now,
                unread_count=0,
            )
            self.session.add(state)
        else:
            state.last_read_message_id = message_id
            state.last_read_at = now
            state.unread_count = 0
        await self.session.flush()
        return state

    async def increment_unread(self, channel_id: UUID, exclude_user_id: UUID) -> None:
        await self.session.execute(
            update(ServerChannelReadState)
            .where(
                ServerChannelReadState.channel_id == channel_id,
                ServerChannelReadState.user_id != exclude_user_id,
            )
            .values(unread_count=ServerChannelReadState.unread_count + 1)
        )

    async def server_unread_total(self, server_id: UUID, user_id: UUID) -> int:
        result = await self.session.scalar(
            select(func.coalesce(func.sum(ServerChannelReadState.unread_count), 0))
            .select_from(ServerChannelReadState)
            .join(ServerChannel, ServerChannel.id == ServerChannelReadState.channel_id)
            .where(
                ServerChannel.server_id == server_id,
                ServerChannelReadState.user_id == user_id,
            )
        )
        return int(result or 0)

    def new_invite_code(self) -> str:
        return _invite_code()

    async def get_user(self, user_id: UUID) -> User | None:
        return (
            await self.session.execute(
                select(User).where(User.id == user_id).options(selectinload(User.profile))
            )
        ).scalar_one_or_none()
