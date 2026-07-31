"""Authenticated WebSocket endpoints."""

import json
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import ValidationError as PydanticValidationError
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.chats.models import ChatParticipant
from app.core.config import settings
from app.core.logging import get_logger
from app.database.redis import get_redis
from app.database.session import get_db
from app.groups.models import GroupMember
from app.users.models import User
from app.websocket.auth import authenticate_websocket
from app.websocket.connection_manager import manager
from app.websocket.schemas import IncomingEvent, WebSocketEvent

router = APIRouter(tags=["WebSocket"])
logger = get_logger(__name__)
WebSocketDb = Annotated[AsyncSession, Depends(get_db)]


async def _chat_member(session: AsyncSession, chat_id: UUID, user_id: UUID) -> bool:
    return bool(
        await session.scalar(
            select(ChatParticipant.id).where(
                ChatParticipant.chat_id == chat_id,
                ChatParticipant.user_id == user_id,
                ChatParticipant.left_at.is_(None),
            )
        )
    )


async def _group_member(session: AsyncSession, group_id: UUID, user_id: UUID) -> bool:
    return bool(
        await session.scalar(
            select(GroupMember.id).where(
                GroupMember.group_id == group_id, GroupMember.user_id == user_id
            )
        )
    )


async def _deny(websocket: WebSocket, reason: str) -> None:
    await websocket.close(code=4403, reason=reason)


async def _receive_room(websocket: WebSocket, user: User, room: str) -> None:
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


async def _authenticated_room(
    websocket: WebSocket, session: AsyncSession, room: str
) -> User | None:
    user = await authenticate_websocket(websocket, session)
    if user is not None:
        await manager.connect(websocket, user.id, {room})
    return user


@router.websocket("/ws/chat/{chat_id}")
async def chat_socket(
    websocket: WebSocket, chat_id: UUID, db: WebSocketDb
) -> None:
    user = await authenticate_websocket(websocket, db)
    if user is None:
        return
    if not await _chat_member(db, chat_id, user.id):
        await _deny(websocket, "You are not a participant in this chat")
        return
    room = f"chat:{chat_id}"
    await manager.connect(websocket, user.id, {room})
    await _receive_room(websocket, user, room)


@router.websocket("/ws/group/{group_id}")
async def group_socket(
    websocket: WebSocket, group_id: UUID, db: WebSocketDb
) -> None:
    user = await authenticate_websocket(websocket, db)
    if user is None:
        return
    if not await _group_member(db, group_id, user.id):
        await _deny(websocket, "You are not a member of this group")
        return
    room = f"group:{group_id}"
    await manager.connect(websocket, user.id, {room})
    await _receive_room(websocket, user, room)


@router.websocket("/ws/servers/{server_id}")
async def server_socket(
    websocket: WebSocket, server_id: UUID, db: WebSocketDb
) -> None:
    from app.servers.websocket.handler import server_websocket

    await server_websocket(websocket, server_id, db)


async def _chat_query_socket(websocket: WebSocket, db: AsyncSession, channel: str) -> None:
    user = await authenticate_websocket(websocket, db)
    if user is None:
        return
    try:
        chat_id = UUID(websocket.query_params["chat_id"])
    except (KeyError, ValueError):
        await websocket.close(code=4400, reason="A valid chat_id query parameter is required")
        return
    if not await _chat_member(db, chat_id, user.id):
        await _deny(websocket, "You are not a participant in this chat")
        return
    room = f"{channel}:{chat_id}"
    await manager.connect(websocket, user.id, {room})
    await _receive_room(websocket, user, room)


@router.websocket("/ws/typing")
async def typing_socket(websocket: WebSocket, db: WebSocketDb) -> None:
    await _chat_query_socket(websocket, db, "typing")


@router.websocket("/ws/recording")
async def recording_socket(websocket: WebSocket, db: WebSocketDb) -> None:
    await _chat_query_socket(websocket, db, "recording")


@router.websocket("/ws/notifications")
async def notification_socket(
    websocket: WebSocket, db: WebSocketDb
) -> None:
    user = await authenticate_websocket(websocket, db)
    if user is None:
        return
    room = f"notifications:{user.id}"
    await manager.connect(websocket, user.id, {room})
    await _receive_room(websocket, user, room)


@router.websocket("/ws/calls")
async def calls_socket(websocket: WebSocket, db: WebSocketDb) -> None:
    from app.calls.websocket import calls_signaling_socket

    await calls_signaling_socket(websocket, db)


@router.websocket("/ws/presence")
async def presence_socket(
    websocket: WebSocket, db: WebSocketDb
) -> None:
    user = await authenticate_websocket(websocket, db)
    if user is None:
        return
    room = "presence"
    await manager.connect(websocket, user.id, {room})
    now = datetime.now(UTC)
    try:
        await get_redis().setex(
            f"presence:{user.id}",
            settings.ws_heartbeat_interval * 3,
            json.dumps({"user_id": str(user.id), "online_since": now.isoformat()}),
        )
    except (RedisError, RuntimeError) as exc:
        logger.warning("presence_redis_write_failed", error=str(exc), user_id=str(user.id))
    user.is_online = True
    await db.commit()
    await manager.broadcast_room(
        room,
        WebSocketEvent(
            type="presence.online", sender_id=user.id, room=room, payload={"user_id": str(user.id)}
        ),
    )
    try:
        while True:
            incoming = IncomingEvent.model_validate_json(await websocket.receive_text())
            if incoming.type in {"ping", "heartbeat"}:
                try:
                    await get_redis().expire(
                        f"presence:{user.id}", settings.ws_heartbeat_interval * 3
                    )
                except (RedisError, RuntimeError) as exc:
                    logger.warning(
                        "presence_heartbeat_failed", error=str(exc), user_id=str(user.id)
                    )
                await websocket.send_json(
                    WebSocketEvent(type="pong", sender_id=user.id).model_dump(mode="json")
                )
    except (WebSocketDisconnect, PydanticValidationError):
        pass
    finally:
        await manager.disconnect(websocket)
        if manager.user_connection_count(user.id) == 0:
            user.is_online = False
            user.last_seen_at = datetime.now(UTC)
            try:
                await get_redis().delete(f"presence:{user.id}")
            except (RedisError, RuntimeError) as exc:
                logger.warning(
                    "presence_redis_delete_failed", error=str(exc), user_id=str(user.id)
                )
            await db.commit()
            await manager.broadcast_room(
                room,
                WebSocketEvent(
                    type="presence.offline",
                    sender_id=user.id,
                    room=room,
                    payload={"user_id": str(user.id), "last_seen_at": user.last_seen_at.isoformat()},
                ),
            )
