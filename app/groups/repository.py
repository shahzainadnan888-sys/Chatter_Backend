"""Group data access layer."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.chats.models import Chat, ChatParticipant
from app.groups.models import (
    Group,
    GroupMember,
    GroupPoll,
)


class GroupRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, instance):
        self.session.add(instance)
        await self.session.flush()
        return instance

    async def get(self, group_id: UUID, *, lock: bool = False) -> Group | None:
        query = select(Group).where(Group.id == group_id, Group.is_active.is_(True))
        if lock:
            query = query.with_for_update()
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_invite_code(self, invite_code: str, *, lock: bool = False) -> Group | None:
        query = select(Group).where(
            Group.invite_code == invite_code, Group.is_active.is_(True)
        )
        if lock:
            query = query.with_for_update()
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: UUID, *, offset: int, limit: int) -> list[Group]:
        result = await self.session.execute(
            select(Group)
            .join(GroupMember, GroupMember.group_id == Group.id)
            .where(GroupMember.user_id == user_id, Group.is_active.is_(True))
            .order_by(Group.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_member(self, group_id: UUID, user_id: UUID) -> GroupMember | None:
        result = await self.session.execute(
            select(GroupMember).where(
                GroupMember.group_id == group_id, GroupMember.user_id == user_id
            )
        )
        return result.scalar_one_or_none()

    async def get_chat(self, group_id: UUID) -> Chat | None:
        result = await self.session.execute(select(Chat).where(Chat.group_id == group_id))
        return result.scalar_one_or_none()

    async def get_chat_participant(
        self, chat_id: UUID, user_id: UUID
    ) -> ChatParticipant | None:
        result = await self.session.execute(
            select(ChatParticipant).where(
                ChatParticipant.chat_id == chat_id,
                ChatParticipant.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def delete_member(self, member: GroupMember) -> None:
        await self.session.delete(member)
        await self.session.flush()

    async def create_poll(self, poll: GroupPoll) -> GroupPoll:
        self.session.add(poll)
        await self.session.flush()
        result = await self.session.execute(
            select(GroupPoll)
            .where(GroupPoll.id == poll.id)
            .options(selectinload(GroupPoll.options))
        )
        return result.scalar_one()

    async def delete_group(self, group: Group) -> None:
        group.is_active = False
        chat = await self.get_chat(group.id)
        if chat is not None:
            chat.is_active = False
        await self.session.flush()
