"""Authorization-aware SQL search."""

from uuid import UUID

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.chats.models import ChatParticipant
from app.groups.models import Group, GroupMember, GroupVisibility
from app.media.models import MediaFile
from app.messages.models import Message, MessageDeletion
from app.users.models import User, UserStatus


class SearchService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _pattern(query: str) -> str:
        return f"%{query.strip()}%"

    async def users(self, query: str, user_id: UUID, limit: int) -> list[User]:
        pattern = self._pattern(query)
        result = await self.session.execute(
            select(User)
            .options(selectinload(User.profile))
            .where(
                User.id != user_id,
                User.status == UserStatus.ACTIVE,
                or_(User.username.ilike(pattern), User.email.ilike(pattern)),
            )
            .order_by(User.username)
            .limit(limit)
        )
        return list(result.scalars().unique())

    async def groups(self, query: str, user_id: UUID, limit: int) -> list[Group]:
        pattern = self._pattern(query)
        member = exists(
            select(GroupMember.id).where(
                GroupMember.group_id == Group.id, GroupMember.user_id == user_id
            )
        )
        result = await self.session.execute(
            select(Group)
            .where(
                Group.is_active.is_(True),
                or_(Group.name.ilike(pattern), Group.description.ilike(pattern)),
                or_(Group.visibility == GroupVisibility.PUBLIC, member),
            )
            .order_by(Group.member_count.desc(), Group.name)
            .limit(limit)
        )
        return list(result.scalars())

    async def messages(self, query: str, user_id: UUID, limit: int) -> list[Message]:
        pattern = self._pattern(query)
        participant = exists(
            select(ChatParticipant.id).where(
                ChatParticipant.chat_id == Message.chat_id,
                ChatParticipant.user_id == user_id,
                ChatParticipant.left_at.is_(None),
            )
        )
        deleted_for_user = exists(
            select(MessageDeletion.id).where(
                MessageDeletion.message_id == Message.id,
                MessageDeletion.user_id == user_id,
            )
        )
        result = await self.session.execute(
            select(Message)
            .where(
                participant,
                ~deleted_for_user,
                Message.is_deleted.is_(False),
                Message.content.ilike(pattern),
            )
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars())

    async def files(self, query: str, user_id: UUID, limit: int) -> list[MediaFile]:
        pattern = self._pattern(query)
        participant = exists(
            select(ChatParticipant.id).where(
                ChatParticipant.chat_id == MediaFile.chat_id,
                ChatParticipant.user_id == user_id,
                ChatParticipant.left_at.is_(None),
            )
        )
        result = await self.session.execute(
            select(MediaFile)
            .where(
                or_(MediaFile.uploader_id == user_id, and_(MediaFile.chat_id.is_not(None), participant)),
                or_(
                    MediaFile.original_filename.ilike(pattern),
                    MediaFile.content_type.ilike(pattern),
                    MediaFile.format.ilike(pattern),
                ),
            )
            .order_by(MediaFile.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars())
