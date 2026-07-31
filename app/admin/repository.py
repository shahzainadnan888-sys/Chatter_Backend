"""Admin persistence and aggregate queries."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.models import AuditLog
from app.groups.models import Group
from app.messages.models import Message
from app.users.models import Report, User, UserStatus


class AdminRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def count(self, model, *filters) -> int:
        value = await self.session.scalar(select(func.count()).select_from(model).where(*filters))
        return int(value or 0)

    async def dashboard(self) -> dict:
        return {
            "users": await self.count(User),
            "active_users": await self.count(User, User.status == UserStatus.ACTIVE),
            "suspended_users": await self.count(User, User.status == UserStatus.SUSPENDED),
            "groups": await self.count(Group),
            "messages": await self.count(Message),
            "open_reports": await self.count(Report, Report.status == "open"),
        }

    async def analytics(self) -> dict:
        data = await self.dashboard()
        now = datetime.now(UTC)
        data.update(
            {
                "new_users_30d": await self.count(
                    User, User.created_at >= now - timedelta(days=30)
                ),
                "messages_24h": await self.count(
                    Message, Message.created_at >= now - timedelta(hours=24)
                ),
                "active_groups": await self.count(Group, Group.is_active.is_(True)),
            }
        )
        return data

    async def users(self, offset: int, limit: int, query: str | None) -> list[User]:
        statement = select(User)
        if query:
            pattern = f"%{query.strip()}%"
            statement = statement.where(
                User.username.ilike(pattern) | User.email.ilike(pattern)
            )
        result = await self.session.execute(
            statement.order_by(User.created_at.desc()).offset(offset).limit(limit)
        )
        return list(result.scalars())

    async def reports(self, offset: int, limit: int, status: str | None) -> list[Report]:
        statement = select(Report)
        if status:
            statement = statement.where(Report.status == status)
        result = await self.session.execute(
            statement.order_by(Report.created_at.desc()).offset(offset).limit(limit)
        )
        return list(result.scalars())

    async def groups(self, offset: int, limit: int, query: str | None) -> list[Group]:
        statement = select(Group)
        if query:
            statement = statement.where(Group.name.ilike(f"%{query.strip()}%"))
        result = await self.session.execute(
            statement.order_by(Group.created_at.desc()).offset(offset).limit(limit)
        )
        return list(result.scalars())

    async def user(self, user_id: UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def audit_logs(
        self, offset: int, limit: int, action: str | None
    ) -> list[AuditLog]:
        statement = select(AuditLog)
        if action:
            statement = statement.where(AuditLog.action == action)
        result = await self.session.execute(
            statement.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)
        )
        return list(result.scalars())

    def add_audit(
        self,
        *,
        actor_id: UUID,
        action: str,
        target_id: UUID,
        details: dict | None,
        ip_address: str | None,
        user_agent: str | None,
    ) -> None:
        self.session.add(
            AuditLog(
                actor_id=actor_id,
                action=action,
                target_type="user",
                target_id=str(target_id),
                details=details,
                ip_address=ip_address,
                user_agent=user_agent,
            )
        )
