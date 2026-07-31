"""Call data access layer."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.calls.enums import CallEventType, CallStatus
from app.calls.models import Call, CallEvent, CallParticipant
from app.chats.models import ChatParticipant
from app.groups.models import GroupMember
from app.users.models import Block, User, UserStatus


class CallRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, call: Call) -> Call:
        self.session.add(call)
        await self.session.flush()
        return call

    async def add_event(
        self,
        *,
        call_id: UUID,
        event_type: CallEventType,
        user_id: UUID | None = None,
        payload: dict | None = None,
    ) -> CallEvent:
        event = CallEvent(
            call_id=call_id,
            user_id=user_id,
            event_type=event_type,
            payload=payload,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def get(self, call_id: UUID, *, lock: bool = False) -> Call | None:
        query = (
            select(Call)
            .where(Call.id == call_id)
            .options(selectinload(Call.participants))
        )
        if lock:
            query = query.with_for_update()
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_room_id(self, room_id: str) -> Call | None:
        result = await self.session.execute(
            select(Call)
            .where(Call.room_id == room_id)
            .options(selectinload(Call.participants))
        )
        return result.scalar_one_or_none()

    async def get_participant(
        self, call_id: UUID, user_id: UUID
    ) -> CallParticipant | None:
        result = await self.session.execute(
            select(CallParticipant).where(
                CallParticipant.call_id == call_id,
                CallParticipant.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_user(self, user_id: UUID) -> User | None:
        result = await self.session.execute(
            select(User).where(User.id == user_id).options(selectinload(User.profile))
        )
        return result.scalar_one_or_none()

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

    async def can_access_chat(self, chat_id: UUID, user_id: UUID) -> bool:
        result = await self.session.scalar(
            select(
                exists().where(
                    ChatParticipant.chat_id == chat_id,
                    ChatParticipant.user_id == user_id,
                    ChatParticipant.left_at.is_(None),
                )
            )
        )
        return bool(result)

    async def can_access_group(self, group_id: UUID, user_id: UUID) -> bool:
        result = await self.session.scalar(
            select(
                exists().where(
                    GroupMember.group_id == group_id,
                    GroupMember.user_id == user_id,
                )
            )
        )
        return bool(result)

    async def history(
        self, user_id: UUID, *, offset: int, limit: int
    ) -> tuple[list[Call], int]:
        filters = [CallParticipant.user_id == user_id]
        total = await self.session.scalar(
            select(func.count(func.distinct(Call.id)))
            .select_from(Call)
            .join(CallParticipant, CallParticipant.call_id == Call.id)
            .where(*filters)
        )
        result = await self.session.execute(
            select(Call)
            .join(CallParticipant, CallParticipant.call_id == Call.id)
            .where(*filters)
            .options(selectinload(Call.participants))
            .order_by(Call.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(result.scalars().unique().all()), int(total or 0)

    async def active_for_user(self, user_id: UUID) -> Call | None:
        live = (
            CallStatus.RINGING,
            CallStatus.ACCEPTED,
            CallStatus.ACTIVE,
        )
        result = await self.session.execute(
            select(Call)
            .join(CallParticipant, CallParticipant.call_id == Call.id)
            .where(
                CallParticipant.user_id == user_id,
                Call.status.in_(live),
                or_(CallParticipant.left_at.is_(None), Call.status == CallStatus.RINGING),
            )
            .options(selectinload(Call.participants))
            .order_by(Call.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def any_video_enabled(self, call_id: UUID) -> bool:
        result = await self.session.scalar(
            select(
                exists().where(
                    CallParticipant.call_id == call_id,
                    CallParticipant.left_at.is_(None),
                    CallParticipant.is_video_enabled.is_(True),
                )
            )
        )
        return bool(result)

    async def is_callable_user(self, user_id: UUID) -> User | None:
        user = await self.get_user(user_id)
        if user is None or user.status != UserStatus.ACTIVE or not user.is_email_verified:
            return None
        return user
