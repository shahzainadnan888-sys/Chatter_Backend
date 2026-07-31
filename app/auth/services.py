"""Authentication business logic."""

import hashlib
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.repository import AuthRepository
from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError, ValidationError
from app.core.config import settings
from app.core.security import (
    create_token_pair,
    decode_token,
    hash_password,
    verify_password,
)
from app.profiles.models import Profile
from app.settings.models import UserSettings
from app.users.models import RefreshToken, User, UserStatus
from app.utils.otp import otp_service
from app.utils.username import normalize_username, validate_username


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.repo = AuthRepository(session)
        self.session = session

    async def signup(
        self,
        *,
        email: str,
        password: str,
        username: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        email = email.lower().strip()
        username = validate_username(username)

        if await self.repo.get_user_by_email(email):
            raise ConflictError("Email is already registered")
        if await self.repo.get_user_by_username(username):
            raise ConflictError("Username is already taken")

        user = User(
            email=email,
            username=username,
            hashed_password=hash_password(password),
            status=UserStatus.ACTIVE,
            is_email_verified=True,
        )
        user.profile = Profile(display_name=username)
        user.settings = UserSettings()
        await self.repo.create_user(user)
        await self.session.commit()

        tokens = await self._issue_tokens(
            user,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return {
            "user": user,
            "tokens": tokens,
        }

    async def login(
        self,
        *,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        email = email.lower().strip()
        user = await self.repo.get_user_by_email(email)
        if user is None or not verify_password(password, user.hashed_password):
            raise UnauthorizedError("Invalid email or password")

        if user.status == UserStatus.SUSPENDED:
            raise ForbiddenError("Account is suspended")
        if user.status == UserStatus.DELETED:
            raise UnauthorizedError("Account has been deleted")
        # Accounts created by the retired verification flow are upgraded after
        # a successful password check instead of requiring an OTP.
        if user.status == UserStatus.PENDING or not user.is_email_verified:
            user.status = UserStatus.ACTIVE
            user.is_email_verified = True
            await self.session.commit()

        tokens = await self._issue_tokens(user, user_agent=user_agent, ip_address=ip_address)
        return {"user": user, "tokens": tokens}

    async def refresh(
        self,
        *,
        refresh_token: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        try:
            payload = decode_token(refresh_token)
        except jwt.ExpiredSignatureError as exc:
            raise UnauthorizedError("Refresh token expired") from exc
        except jwt.InvalidTokenError as exc:
            raise UnauthorizedError("Invalid refresh token") from exc

        if payload.get("type") != "refresh":
            raise UnauthorizedError("Invalid token type")

        jti = payload.get("jti")
        user_id = payload.get("sub")
        if not jti or not user_id:
            raise UnauthorizedError("Invalid token payload")

        stored = await self.repo.get_refresh_token_by_jti(jti)
        if stored is None or stored.revoked:
            raise UnauthorizedError("Refresh token revoked")
        if stored.token_hash != _hash_token(refresh_token):
            raise UnauthorizedError("Refresh token mismatch")
        if stored.expires_at.replace(tzinfo=UTC) < datetime.now(UTC):
            raise UnauthorizedError("Refresh token expired")

        # Rotate: revoke old, issue new
        await self.repo.revoke_refresh_token(jti)
        user = await self.repo.get_user_by_id(UUID(user_id))
        if user is None:
            raise UnauthorizedError("User not found")

        tokens = await self._issue_tokens(user, user_agent=user_agent, ip_address=ip_address)
        return {"user": user, "tokens": tokens}

    async def logout(self, *, refresh_token: str | None, access_jti: str | None = None) -> None:
        if refresh_token:
            try:
                payload = decode_token(refresh_token)
                jti = payload.get("jti")
                if jti:
                    await self.repo.revoke_refresh_token(jti)
            except jwt.InvalidTokenError:
                pass

        if access_jti:
            from app.core.config import settings
            from app.database.redis import get_redis

            redis = get_redis()
            await redis.setex(
                f"token:blacklist:{access_jti}",
                settings.access_token_expire_minutes * 60,
                "1",
            )

    async def request_password_reset(self, *, email: str) -> dict[str, str]:
        email = email.lower().strip()
        user = await self.repo.get_user_by_email(email)
        if user is None:
            raise ValidationError("No account found for this email")

        otp = otp_service.generate()
        await otp_service.store(email=email, otp=otp, purpose="password_reset")
        return {
            "success": True,
            "message": "OTP generated successfully.",
            "development": True,
            "otp": otp,
            "expires_in": settings.otp_expiry_minutes * 60,
        }

    async def confirm_password_reset(
        self,
        *,
        email: str,
        otp: str,
        new_password: str,
    ) -> dict[str, str]:
        email = email.lower().strip()
        await otp_service.verify(email=email, otp=otp, purpose="password_reset")
        user = await self.repo.get_user_by_email(email)
        if user is None:
            raise ValidationError("Invalid reset request")

        user.hashed_password = hash_password(new_password)
        await self.repo.revoke_all_user_tokens(user.id)
        await self.session.commit()
        return {"message": "Password updated successfully"}

    async def change_password(
        self,
        *,
        user: User,
        current_password: str,
        new_password: str,
    ) -> dict[str, str]:
        if not verify_password(current_password, user.hashed_password):
            raise UnauthorizedError("Current password is incorrect")
        user.hashed_password = hash_password(new_password)
        await self.repo.revoke_all_user_tokens(user.id)
        await self.session.commit()
        return {"message": "Password changed successfully"}

    async def check_username_available(self, username: str) -> dict[str, Any]:
        try:
            normalized = validate_username(username)
        except ValidationError as exc:
            return {"available": False, "username": normalize_username(username), "reason": str(exc.message)}

        existing = await self.repo.get_user_by_username(normalized)
        return {
            "available": existing is None,
            "username": normalized,
            "reason": None if existing is None else "Username is already taken",
        }

    async def _issue_tokens(
        self,
        user: User,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        pair = create_token_pair(
            str(user.id),
            extra_claims={"username": user.username, "role": user.role.value},
        )
        refresh = RefreshToken(
            user_id=user.id,
            jti=pair["refresh_jti"],
            token_hash=_hash_token(pair["refresh_token"]),
            expires_at=pair["refresh_expires_at"],
            user_agent=user_agent,
            ip_address=ip_address,
        )
        await self.repo.save_refresh_token(refresh)
        await self.session.commit()
        return {
            "access_token": pair["access_token"],
            "refresh_token": pair["refresh_token"],
            "token_type": "bearer",
            "expires_in": pair["expires_in"],
        }
