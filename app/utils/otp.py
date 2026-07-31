"""Secure local-development OTP generation and Redis storage."""

import json
import secrets
from typing import Any

from app.core.config import settings
from app.core.exceptions import UnauthorizedError, ValidationError
from app.database.redis import get_redis


class OTPService:
    def _key(self, purpose: str, email: str) -> str:
        return f"otp:{purpose}:{email.lower()}"

    def generate(self) -> str:
        length = settings.otp_length
        upper = 10**length
        return str(secrets.randbelow(upper)).zfill(length)

    async def exists(self, *, email: str, purpose: str) -> bool:
        return bool(await get_redis().exists(self._key(purpose, email)))

    async def store(
        self,
        *,
        email: str,
        otp: str,
        purpose: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        redis = get_redis()
        payload = {
            "otp": otp,
            "attempts": 0,
            "metadata": metadata or {},
        }
        await redis.setex(
            self._key(purpose, email),
            settings.otp_expiry_minutes * 60,
            json.dumps(payload),
        )

    async def regenerate_for_resend(self, *, email: str, purpose: str) -> str:
        """Atomically replace an existing OTP while preserving signup metadata."""
        redis = get_redis()
        otp = self.generate()
        expiry_seconds = settings.otp_expiry_minutes * 60
        script = """
        local raw = redis.call('GET', KEYS[1])
        if not raw then return 0 end

        local payload = cjson.decode(raw)
        payload['otp'] = ARGV[1]
        payload['attempts'] = 0
        redis.call('SETEX', KEYS[1], ARGV[2], cjson.encode(payload))
        return 1
        """
        result = await redis.eval(
            script,
            1,
            self._key(purpose, email),
            otp,
            expiry_seconds,
        )
        if int(result) == 0:
            raise ValidationError(
                "No active verification request was found. Please start again."
            )
        return otp

    async def verify(self, *, email: str, otp: str, purpose: str) -> dict[str, Any]:
        redis = get_redis()
        key = self._key(purpose, email)
        raw = await redis.get(key)
        if not raw:
            raise UnauthorizedError("OTP expired or not found")

        payload = json.loads(raw)
        attempts = int(payload.get("attempts", 0))
        if attempts >= settings.max_otp_attempts:
            await redis.delete(key)
            raise UnauthorizedError("Maximum OTP attempts exceeded")

        if payload.get("otp") != otp:
            payload["attempts"] = attempts + 1
            ttl = await redis.ttl(key)
            await redis.setex(key, ttl if ttl > 0 else settings.otp_expiry_minutes * 60, json.dumps(payload))
            remaining = settings.max_otp_attempts - payload["attempts"]
            raise UnauthorizedError(f"Invalid OTP. {remaining} attempts remaining.")

        await redis.delete(key)
        return payload.get("metadata") or {}

    async def delete(self, *, email: str, purpose: str) -> None:
        await get_redis().delete(self._key(purpose, email))


otp_service = OTPService()
