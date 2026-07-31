"""Redis-backed voice/video channel participant state."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.database.redis import get_redis

VOICE_TTL_SECONDS = 60 * 60 * 6


def _key(channel_id: UUID | str) -> str:
    return f"server:voice:{channel_id}"


async def join_channel(
    channel_id: UUID,
    user_id: UUID,
    *,
    muted: bool = False,
    deafened: bool = False,
    camera_enabled: bool = False,
    screen_sharing: bool = False,
) -> dict[str, Any]:
    redis = get_redis()
    state = {
        "user_id": str(user_id),
        "muted": muted,
        "deafened": deafened,
        "camera_enabled": camera_enabled,
        "screen_sharing": screen_sharing,
        "joined_at": datetime.now(UTC).isoformat(),
    }
    await redis.hset(_key(channel_id), str(user_id), json.dumps(state))
    await redis.expire(_key(channel_id), VOICE_TTL_SECONDS)
    return state


async def leave_channel(channel_id: UUID, user_id: UUID) -> bool:
    redis = get_redis()
    removed = await redis.hdel(_key(channel_id), str(user_id))
    return bool(removed)


async def update_state(
    channel_id: UUID,
    user_id: UUID,
    **fields: bool | None,
) -> dict[str, Any] | None:
    redis = get_redis()
    raw = await redis.hget(_key(channel_id), str(user_id))
    if not raw:
        return None
    state = json.loads(raw)
    for key, value in fields.items():
        if value is not None and key in {
            "muted",
            "deafened",
            "camera_enabled",
            "screen_sharing",
        }:
            state[key] = value
    await redis.hset(_key(channel_id), str(user_id), json.dumps(state))
    await redis.expire(_key(channel_id), VOICE_TTL_SECONDS)
    return state


async def list_participants(channel_id: UUID) -> list[dict[str, Any]]:
    redis = get_redis()
    mapping = await redis.hgetall(_key(channel_id))
    rows: list[dict[str, Any]] = []
    for raw in mapping.values():
        rows.append(json.loads(raw))
    rows.sort(key=lambda r: r.get("joined_at") or "")
    return rows
