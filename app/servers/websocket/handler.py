"""Server WebSocket room handler."""

from __future__ import annotations

import json
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.servers.events.emitter import channel_room, server_room
from app.servers.models import ServerMember
from app.servers.models.enums import MemberStatus
from app.websocket.auth import authenticate_websocket
from app.websocket.connection_manager import manager
from app.websocket.schemas import IncomingEvent, WebSocketEvent


async def _is_server_member(session: AsyncSession, server_id: UUID, user_id: UUID) -> bool:
    return bool(
        await session.scalar(
            select(ServerMember.id).where(
                ServerMember.server_id == server_id,
                ServerMember.user_id == user_id,
                ServerMember.status.notin_([MemberStatus.LEFT, MemberStatus.BANNED]),
            )
        )
    )


async def server_websocket(
    websocket: WebSocket, server_id: UUID, session: AsyncSession
) -> None:
    user = await authenticate_websocket(websocket, session)
    if user is None:
        return
    if not await _is_server_member(session, server_id, user.id):
        await websocket.close(code=4403, reason="You are not a member of this server")
        return

    room = server_room(server_id)
    channel_id_raw = websocket.query_params.get("channel_id")
    rooms = {room}
    if channel_id_raw:
        try:
            channel_id = UUID(channel_id_raw)
            rooms.add(channel_room(channel_id))
        except ValueError:
            await websocket.close(code=4400, reason="Invalid channel_id")
            return

    await manager.connect(websocket, user.id, rooms)
    await websocket.send_json(
        WebSocketEvent(
            type="connected",
            sender_id=user.id,
            room=room,
            payload={"server_id": str(server_id), "rooms": sorted(rooms)},
        ).model_dump(mode="json")
    )

    try:
        while True:
            try:
                incoming = IncomingEvent.model_validate_json(await websocket.receive_text())
            except (PydanticValidationError, json.JSONDecodeError):
                await websocket.send_json(
                    WebSocketEvent(
                        type="error", payload={"message": "Invalid event payload"}
                    ).model_dump(mode="json")
                )
                continue

            if incoming.type == "ping":
                await websocket.send_json(
                    WebSocketEvent(type="pong", sender_id=user.id).model_dump(mode="json")
                )
                continue

            if incoming.type in {"typing_started", "typing_stopped"}:
                target_room = room
                cid = incoming.payload.get("channel_id")
                if cid:
                    target_room = channel_room(cid)
                event = WebSocketEvent(
                    type=incoming.type,
                    sender_id=user.id,
                    room=target_room,
                    payload={
                        **incoming.payload,
                        "user_id": str(user.id),
                        "username": user.username,
                    },
                )
                await manager.broadcast_room(target_room, event)
                await manager.broadcast_room(room, event)
                continue

            if incoming.type.startswith("webrtc_"):
                # WebRTC signaling relay for voice/video channels
                target_user = incoming.payload.get("target_user_id")
                event = WebSocketEvent(
                    type=incoming.type,
                    sender_id=user.id,
                    room=room,
                    payload=incoming.payload,
                )
                if target_user:
                    try:
                        await manager.send_to_user(UUID(str(target_user)), event)
                    except Exception:
                        await manager.broadcast_room(room, event)
                else:
                    await manager.broadcast_room(room, event)
                continue

            event = WebSocketEvent(
                type=incoming.type,
                sender_id=user.id,
                room=room,
                payload=incoming.payload,
            )
            await manager.broadcast_room(room, event)
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(websocket)
