"""Server WebSocket event helpers."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.websocket.connection_manager import manager
from app.websocket.schemas import WebSocketEvent


def server_room(server_id: UUID | str) -> str:
    return f"server:{server_id}"


def channel_room(channel_id: UUID | str) -> str:
    return f"server_channel:{channel_id}"


async def emit_server_event(
    server_id: UUID,
    event_type: str,
    *,
    sender_id: UUID | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    await manager.broadcast_room(
        server_room(server_id),
        WebSocketEvent(
            type=event_type,
            sender_id=sender_id,
            room=server_room(server_id),
            payload=payload or {},
        ),
    )


async def emit_channel_event(
    channel_id: UUID,
    event_type: str,
    *,
    sender_id: UUID | None = None,
    payload: dict[str, Any] | None = None,
    also_server_id: UUID | None = None,
) -> None:
    event = WebSocketEvent(
        type=event_type,
        sender_id=sender_id,
        room=channel_room(channel_id),
        payload=payload or {},
    )
    await manager.broadcast_room(channel_room(channel_id), event)
    if also_server_id is not None:
        await manager.broadcast_room(
            server_room(also_server_id),
            WebSocketEvent(
                type=event_type,
                sender_id=sender_id,
                room=server_room(also_server_id),
                payload=payload or {},
            ),
        )
