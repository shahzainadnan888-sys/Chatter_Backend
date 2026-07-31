"""Status data access layer."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, delete, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.chats.models import Chat, ChatParticipant, ChatType
from app.groups.models import GroupMember
from app.status.models import (
    Status,
    StatusMedia,
    StatusMute,
    StatusReaction,
    StatusReply,
    StatusViewer,
)
from app.users.models import Block, Friendship, User


class StatusRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, status: Status) -> Status:
        self.session.add(status)
        await self.session.flush()
        return status

    async def add_media(self, media: StatusMedia) -> StatusMedia:
        self.session.add(media)
        await self.session.flush()
        return media

    async def get(self, status_id: UUID, *, lock: bool = False) -> Status | None:
        query = (
            select(Status)
            .where(Status.id == status_id)
            .options(
                selectinload(Status.author).selectinload(User.profile),
                selectinload(Status.media_items),
                selectinload(Status.viewers),
                selectinload(Status.reactions),
                selectinload(Status.replies),
            )
        )
        if lock:
            query = query.with_for_update()
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def delete(self, status: Status) -> None:
        await self.session.delete(status)
        await self.session.flush()

    async def list_by_user(
        self, user_id: UUID, *, now: datetime, include_archived: bool = False
    ) -> list[Status]:
        filters = [
            Status.user_id == user_id,
            Status.expires_at > now,
        ]
        if not include_archived:
            filters.append(Status.archived_at.is_(None))
        result = await self.session.execute(
            select(Status)
            .where(*filters)
            .options(
                selectinload(Status.author).selectinload(User.profile),
                selectinload(Status.media_items),
                selectinload(Status.viewers),
                selectinload(Status.reactions),
                selectinload(Status.replies),
            )
            .order_by(Status.created_at.desc())
        )
        return list(result.scalars().unique().all())

    async def list_feed_statuses(
        self, author_ids: set[UUID], *, now: datetime
    ) -> list[Status]:
        if not author_ids:
            return []
        result = await self.session.execute(
            select(Status)
            .where(
                Status.user_id.in_(author_ids),
                Status.expires_at > now,
                Status.archived_at.is_(None),
            )
            .options(
                selectinload(Status.author).selectinload(User.profile),
                selectinload(Status.media_items),
                selectinload(Status.viewers),
                selectinload(Status.reactions),
                selectinload(Status.replies),
            )
            .order_by(Status.created_at.desc())
        )
        return list(result.scalars().unique().all())

    async def friend_ids(self, user_id: UUID) -> set[UUID]:
        result = await self.session.execute(
            select(Friendship.friend_id).where(Friendship.user_id == user_id)
        )
        return set(result.scalars().all())

    async def shared_group_peer_ids(self, user_id: UUID) -> set[UUID]:
        """Users who share an active group chat or group membership with user_id."""
        group_chat_peers = (
            select(ChatParticipant.user_id)
            .where(
                ChatParticipant.left_at.is_(None),
                ChatParticipant.user_id != user_id,
                ChatParticipant.chat_id.in_(
                    select(ChatParticipant.chat_id)
                    .join(Chat, Chat.id == ChatParticipant.chat_id)
                    .where(
                        ChatParticipant.user_id == user_id,
                        ChatParticipant.left_at.is_(None),
                        Chat.type == ChatType.GROUP,
                    )
                ),
            )
        )
        group_members = (
            select(GroupMember.user_id)
            .where(
                GroupMember.user_id != user_id,
                GroupMember.group_id.in_(
                    select(GroupMember.group_id).where(GroupMember.user_id == user_id)
                ),
            )
        )
        result = await self.session.execute(
            select(User.id).where(or_(User.id.in_(group_chat_peers), User.id.in_(group_members)))
        )
        return set(result.scalars().all())

    async def is_blocked_either(self, user_a: UUID, user_b: UUID) -> bool:
        result = await self.session.scalar(
            select(
                exists().where(
                    or_(
                        and_(Block.blocker_id == user_a, Block.blocked_id == user_b),
                        and_(Block.blocker_id == user_b, Block.blocked_id == user_a),
                    )
                )
            )
        )
        return bool(result)

    async def are_friends(self, user_id: UUID, friend_id: UUID) -> bool:
        result = await self.session.scalar(
            select(
                exists().where(
                    Friendship.user_id == user_id,
                    Friendship.friend_id == friend_id,
                )
            )
        )
        return bool(result)

    async def share_group(self, user_a: UUID, user_b: UUID) -> bool:
        peers = await self.shared_group_peer_ids(user_a)
        return user_b in peers

    async def get_viewer(
        self, status_id: UUID, viewer_id: UUID
    ) -> StatusViewer | None:
        result = await self.session.execute(
            select(StatusViewer).where(
                StatusViewer.status_id == status_id,
                StatusViewer.viewer_id == viewer_id,
            )
        )
        return result.scalar_one_or_none()

    async def upsert_viewer(self, status_id: UUID, viewer_id: UUID) -> StatusViewer:
        existing = await self.get_viewer(status_id, viewer_id)
        now = datetime.now(UTC)
        if existing:
            existing.viewed_at = now
            await self.session.flush()
            return existing
        viewer = StatusViewer(status_id=status_id, viewer_id=viewer_id, viewed_at=now)
        self.session.add(viewer)
        await self.session.flush()
        return viewer

    async def get_reaction(
        self, status_id: UUID, user_id: UUID
    ) -> StatusReaction | None:
        result = await self.session.execute(
            select(StatusReaction).where(
                StatusReaction.status_id == status_id,
                StatusReaction.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def upsert_reaction(
        self, status_id: UUID, user_id: UUID, emoji: str
    ) -> StatusReaction:
        existing = await self.get_reaction(status_id, user_id)
        if existing:
            existing.emoji = emoji
            await self.session.flush()
            return existing
        reaction = StatusReaction(status_id=status_id, user_id=user_id, emoji=emoji)
        self.session.add(reaction)
        await self.session.flush()
        return reaction

    async def delete_reaction(self, status_id: UUID, user_id: UUID) -> bool:
        result = await self.session.execute(
            delete(StatusReaction).where(
                StatusReaction.status_id == status_id,
                StatusReaction.user_id == user_id,
            )
        )
        return bool(result.rowcount)

    async def create_reply(
        self, status_id: UUID, sender_id: UUID, message: str
    ) -> StatusReply:
        reply = StatusReply(status_id=status_id, sender_id=sender_id, message=message)
        self.session.add(reply)
        await self.session.flush()
        await self.session.refresh(reply)
        return reply

    async def list_viewers(self, status_id: UUID) -> list[StatusViewer]:
        result = await self.session.execute(
            select(StatusViewer)
            .where(StatusViewer.status_id == status_id)
            .options(selectinload(StatusViewer.viewer).selectinload(User.profile))
            .order_by(StatusViewer.viewed_at.desc())
        )
        return list(result.scalars().unique().all())

    async def muted_author_ids(self, viewer_id: UUID) -> set[UUID]:
        result = await self.session.execute(
            select(StatusMute.author_id).where(
                StatusMute.viewer_id == viewer_id,
                StatusMute.is_active.is_(True),
            )
        )
        return set(result.scalars().all())

    async def set_mute(self, viewer_id: UUID, author_id: UUID, *, muted: bool) -> None:
        result = await self.session.execute(
            select(StatusMute).where(
                StatusMute.viewer_id == viewer_id,
                StatusMute.author_id == author_id,
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            if muted:
                self.session.add(
                    StatusMute(viewer_id=viewer_id, author_id=author_id, is_active=True)
                )
        else:
            row.is_active = muted
        await self.session.flush()

    async def counts(self, status_id: UUID) -> tuple[int, int, int]:
        viewers = await self.session.scalar(
            select(func.count()).select_from(StatusViewer).where(StatusViewer.status_id == status_id)
        )
        reactions = await self.session.scalar(
            select(func.count())
            .select_from(StatusReaction)
            .where(StatusReaction.status_id == status_id)
        )
        replies = await self.session.scalar(
            select(func.count()).select_from(StatusReply).where(StatusReply.status_id == status_id)
        )
        return int(viewers or 0), int(reactions or 0), int(replies or 0)

    async def reaction_user_ids(self, status_id: UUID) -> set[UUID]:
        result = await self.session.execute(
            select(StatusReaction.user_id).where(StatusReaction.status_id == status_id)
        )
        return set(result.scalars().all())

    async def reply_sender_ids(self, status_id: UUID) -> set[UUID]:
        result = await self.session.execute(
            select(StatusReply.sender_id).where(StatusReply.status_id == status_id)
        )
        return set(result.scalars().all())

    async def get_user(self, user_id: UUID) -> User | None:
        result = await self.session.execute(
            select(User).where(User.id == user_id).options(selectinload(User.profile))
        )
        return result.scalar_one_or_none()

    async def get_reply(self, reply_id: UUID) -> StatusReply | None:
        result = await self.session.execute(
            select(StatusReply)
            .where(StatusReply.id == reply_id)
            .options(selectinload(StatusReply.sender).selectinload(User.profile))
        )
        return result.scalar_one_or_none()
