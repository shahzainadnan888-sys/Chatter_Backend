"""Call module constants and Redis key helpers."""

from uuid import UUID

from app.core.config import settings

DEFAULT_RING_TIMEOUT_SECONDS = 30
DEFAULT_MAX_CALL_DURATION_SECONDS = 3_600
ICE_BUFFER_TTL_SECONDS = 120
SESSION_TTL_PADDING_SECONDS = 120

# Presence restoration TTL while a user is in a call lifecycle.
PRESENCE_OVERRIDE_TTL_SECONDS = 7_200


def ring_timeout_seconds() -> int:
    return max(5, int(settings.call_ring_timeout_seconds))


def max_call_duration_seconds() -> int:
    return max(60, int(settings.max_call_duration_seconds))


def session_key(call_id: UUID | str) -> str:
    return f"call:session:{call_id}"


def user_active_key(user_id: UUID | str) -> str:
    return f"call:active:{user_id}"


def user_busy_key(user_id: UUID | str) -> str:
    return f"call:busy:{user_id}"


def ring_key(call_id: UUID | str) -> str:
    return f"call:ring:{call_id}"


def ice_buffer_key(call_id: UUID | str, user_id: UUID | str) -> str:
    return f"call:ice:{call_id}:{user_id}"


def invite_key(call_id: UUID | str) -> str:
    return f"call:invite:{call_id}"


def presence_backup_key(user_id: UUID | str) -> str:
    return f"call:presence_backup:{user_id}"


def signaling_room(call_id: UUID | str) -> str:
    return f"call:{call_id}"


def user_signaling_room(user_id: UUID | str) -> str:
    return f"calls:user:{user_id}"
