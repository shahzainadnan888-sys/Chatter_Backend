"""Group business logic."""

import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.chats.models import Chat, ChatParticipant, ChatType
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.groups.models import (
    Group,
    GroupAnnouncement,
    GroupInvite,
    GroupMember,
    GroupMemberRole,
    GroupPoll,
    PollOption,
)
from app.groups.repository import GroupRepository
from app.groups.schemas import (
    AnnouncementCreateRequest,
    GroupCreateRequest,
    GroupInviteRequest,
    GroupUpdateRequest,
    PollCreateRequest,
)
from app.users.models import User


class GroupService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = GroupRepository(session)

    async def _group(self, group_id: UUID, *, lock: bool = False) -> Group:
        group = await self.repo.get(group_id, lock=lock)
        if group is None:
            raise NotFoundError("Group not found")
        return group

    async def _member(self, group_id: UUID, user_id: UUID) -> GroupMember:
        member = await self.repo.get_member(group_id, user_id)
        if member is None:
            raise ForbiddenError("You are not a member of this group")
        return member

    async def _admin(self, group_id: UUID, user_id: UUID) -> GroupMember:
        member = await self._member(group_id, user_id)
        if member.role not in (GroupMemberRole.OWNER, GroupMemberRole.ADMIN):
            raise ForbiddenError("Group owner or admin access required")
        return member

    async def create(self, body: GroupCreateRequest, user: User) -> Group:
        now = datetime.now(UTC)
        group = Group(
            **body.model_dump(),
            owner_id=user.id,
            invite_code=secrets.token_urlsafe(8),
            member_count=1,
        )
        self.session.add(group)
        await self.session.flush()
        self.session.add_all(
            [
                GroupMember(
                    group_id=group.id,
                    user_id=user.id,
                    role=GroupMemberRole.OWNER,
                    joined_at=now,
                ),
                Chat(
                    type=ChatType.GROUP,
                    title=group.name,
                    group_id=group.id,
                    participants=[
                        ChatParticipant(user_id=user.id, joined_at=now),
                    ],
                ),
            ]
        )
        await self.session.commit()
        await self.session.refresh(group)
        return group

    async def list(self, user: User, *, page: int, page_size: int) -> list[Group]:
        return await self.repo.list_for_user(
            user.id, offset=(page - 1) * page_size, limit=page_size
        )

    async def get(self, group_id: UUID, user: User) -> Group:
        group = await self._group(group_id)
        await self._member(group_id, user.id)
        return group

    async def update(self, group_id: UUID, body: GroupUpdateRequest, user: User) -> Group:
        group = await self._group(group_id)
        await self._admin(group_id, user.id)
        if body.max_members is not None and body.max_members < group.member_count:
            raise ValidationError("max_members cannot be lower than the current member count")
        for field, value in body.model_dump(exclude_unset=True).items():
            setattr(group, field, value)
        if body.name is not None:
            chat = await self.repo.get_chat(group_id)
            if chat is not None:
                chat.title = body.name
        await self.session.commit()
        await self.session.refresh(group)
        return group

    async def delete(self, group_id: UUID, user: User) -> None:
        group = await self._group(group_id)
        if group.owner_id != user.id:
            raise ForbiddenError("Only the group owner can delete the group")
        await self.repo.delete_group(group)
        await self.session.commit()

    async def join(self, invite_code: str, user: User) -> Group:
        group = await self.repo.get_by_invite_code(invite_code.strip(), lock=True)
        if group is None:
            raise NotFoundError("Invalid group invite code")
        if await self.repo.get_member(group.id, user.id):
            raise ConflictError("You are already a member of this group")
        if group.member_count >= group.max_members:
            raise ConflictError("Group has reached its member limit")
        now = datetime.now(UTC)
        self.session.add(
            GroupMember(group_id=group.id, user_id=user.id, joined_at=now)
        )
        chat = await self.repo.get_chat(group.id)
        if chat is None:
            raise NotFoundError("Group chat not found")
        participant = await self.repo.get_chat_participant(chat.id, user.id)
        if participant is None:
            self.session.add(
                ChatParticipant(chat_id=chat.id, user_id=user.id, joined_at=now)
            )
        else:
            participant.left_at = None
            participant.joined_at = now
        group.member_count += 1
        await self.session.commit()
        await self.session.refresh(group)
        return group

    async def leave(self, group_id: UUID, user: User) -> None:
        group = await self._group(group_id, lock=True)
        member = await self._member(group_id, user.id)
        if member.role == GroupMemberRole.OWNER:
            raise ForbiddenError("The owner must transfer ownership or delete the group")
        await self.repo.delete_member(member)
        chat = await self.repo.get_chat(group_id)
        if chat is not None:
            participant = await self.repo.get_chat_participant(chat.id, user.id)
            if participant is not None:
                participant.left_at = datetime.now(UTC)
        group.member_count = max(0, group.member_count - 1)
        await self.session.commit()

    async def invite(self, body: GroupInviteRequest, user: User) -> GroupInvite:
        await self._group(body.group_id)
        await self._admin(body.group_id, user.id)
        if body.invited_user_id and await self.repo.get_member(
            body.group_id, body.invited_user_id
        ):
            raise ConflictError("User is already a member")
        invite = GroupInvite(
            group_id=body.group_id,
            invited_by_id=user.id,
            invited_user_id=body.invited_user_id,
            email=str(body.email).lower() if body.email else None,
            token=secrets.token_urlsafe(32),
            expires_at=datetime.now(UTC) + timedelta(hours=body.expires_in_hours),
        )
        await self.repo.add(invite)
        await self.session.commit()
        await self.session.refresh(invite)
        return invite

    async def remove_member(self, group_id: UUID, target_id: UUID, user: User) -> None:
        actor = await self._admin(group_id, user.id)
        target = await self._member(group_id, target_id)
        if target.role == GroupMemberRole.OWNER:
            raise ForbiddenError("The group owner cannot be removed")
        if actor.role == GroupMemberRole.ADMIN and target.role == GroupMemberRole.ADMIN:
            raise ForbiddenError("Only the owner can remove an admin")
        group = await self._group(group_id, lock=True)
        await self.repo.delete_member(target)
        chat = await self.repo.get_chat(group_id)
        if chat is not None:
            participant = await self.repo.get_chat_participant(chat.id, target_id)
            if participant is not None:
                participant.left_at = datetime.now(UTC)
        group.member_count = max(0, group.member_count - 1)
        await self.session.commit()

    async def set_role(
        self, group_id: UUID, target_id: UUID, role: GroupMemberRole, user: User
    ) -> GroupMember:
        group = await self._group(group_id)
        if group.owner_id != user.id:
            raise ForbiddenError("Only the owner can change member roles")
        if target_id == user.id or role == GroupMemberRole.OWNER:
            raise ValidationError("Ownership changes are not supported by this endpoint")
        target = await self._member(group_id, target_id)
        target.role = role
        await self.session.commit()
        await self.session.refresh(target)
        return target

    async def announcement(
        self, body: AnnouncementCreateRequest, user: User
    ) -> GroupAnnouncement:
        await self._group(body.group_id)
        await self._admin(body.group_id, user.id)
        announcement = GroupAnnouncement(
            **body.model_dump(), author_id=user.id
        )
        await self.repo.add(announcement)
        await self.session.commit()
        await self.session.refresh(announcement)
        return announcement

    async def poll(self, body: PollCreateRequest, user: User) -> GroupPoll:
        await self._group(body.group_id)
        await self._member(body.group_id, user.id)
        closes_at = body.closes_at
        if closes_at and closes_at.tzinfo is None:
            closes_at = closes_at.replace(tzinfo=UTC)
        if closes_at and closes_at <= datetime.now(UTC):
            raise ValidationError("Poll closing time must be in the future")
        normalized = [option.strip() for option in body.options]
        if any(not option for option in normalized) or len(set(normalized)) != len(normalized):
            raise ValidationError("Poll options must be non-empty and unique")
        values = body.model_dump(exclude={"options"})
        values["closes_at"] = closes_at
        poll = GroupPoll(
            **values,
            author_id=user.id,
            options=[
                PollOption(text=text, position=index)
                for index, text in enumerate(normalized)
            ],
        )
        poll = await self.repo.create_poll(poll)
        await self.session.commit()
        return poll
