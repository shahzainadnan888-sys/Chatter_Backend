"""Admin business logic with privilege checks and audit logging."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.repository import AdminRepository
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.users.models import RefreshToken, User, UserRole, UserStatus


class AdminService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AdminRepository(session)

    async def _target(self, actor: User, target_id: UUID) -> User:
        target = await self.repo.user(target_id)
        if target is None:
            raise NotFoundError("User not found")
        if actor.id == target.id:
            raise ValidationError("You cannot perform this action on your own account")
        if target.role == UserRole.SUPERADMIN:
            raise ForbiddenError("Superadmin accounts cannot be modified")
        if actor.role != UserRole.SUPERADMIN and target.role in {UserRole.ADMIN, UserRole.MODERATOR}:
            raise ForbiddenError("You cannot modify an equal or higher privileged user")
        return target

    async def _commit_action(
        self,
        actor: User,
        target: User,
        action: str,
        *,
        details: dict | None,
        ip_address: str | None,
        user_agent: str | None,
    ) -> User:
        self.repo.add_audit(
            actor_id=actor.id,
            action=action,
            target_id=target.id,
            details=details,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.session.commit()
        return target

    async def suspend(
        self,
        actor: User,
        target_id: UUID,
        reason: str | None,
        suspended_until: datetime | None,
        ip_address: str | None,
        user_agent: str | None,
    ) -> User:
        target = await self._target(actor, target_id)
        target.status = UserStatus.SUSPENDED
        target.suspension_reason = reason
        target.suspended_until = suspended_until
        await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == target.id, RefreshToken.revoked.is_(False))
            .values(revoked=True)
        )
        return await self._commit_action(
            actor,
            target,
            "suspend_user",
            details={"reason": reason, "suspended_until": str(suspended_until)},
            ip_address=ip_address,
            user_agent=user_agent,
        )

    async def unsuspend(
        self, actor: User, target_id: UUID, ip_address: str | None, user_agent: str | None
    ) -> User:
        target = await self._target(actor, target_id)
        target.status = UserStatus.ACTIVE
        target.suspension_reason = None
        target.suspended_until = None
        return await self._commit_action(
            actor,
            target,
            "unsuspend_user",
            details=None,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    async def delete(
        self,
        actor: User,
        target_id: UUID,
        reason: str | None,
        ip_address: str | None,
        user_agent: str | None,
    ) -> User:
        target = await self._target(actor, target_id)
        target.status = UserStatus.DELETED
        target.is_online = False
        target.suspension_reason = reason
        await self.session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == target.id, RefreshToken.revoked.is_(False))
            .values(revoked=True)
        )
        return await self._commit_action(
            actor,
            target,
            "delete_user",
            details={"reason": reason},
            ip_address=ip_address,
            user_agent=user_agent,
        )

    async def set_role(
        self,
        actor: User,
        target_id: UUID,
        role: UserRole,
        ip_address: str | None,
        user_agent: str | None,
    ) -> User:
        if actor.role != UserRole.SUPERADMIN:
            raise ForbiddenError("Only superadmins can change user roles")
        target = await self._target(actor, target_id)
        if role == UserRole.SUPERADMIN:
            raise ForbiddenError("Superadmin role cannot be assigned through this endpoint")
        old_role = target.role.value
        target.role = role
        return await self._commit_action(
            actor,
            target,
            "change_user_role",
            details={"old_role": old_role, "new_role": role.value},
            ip_address=ip_address,
            user_agent=user_agent,
        )
