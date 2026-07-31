"""In-process call signaling connection manager with ring timeouts."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Awaitable, Callable
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect

from app.calls.constants import signaling_room, user_signaling_room
from app.calls.events import SignalingOutgoing
from app.core.logging import get_logger

logger = get_logger(__name__)

TimeoutHandler = Callable[[UUID], Awaitable[None]]


class CallSignalingManager:
    """Tracks authenticated call-signaling sockets and scheduled ring timeouts."""

    def __init__(self) -> None:
        self._user_sockets: dict[UUID, set[WebSocket]] = defaultdict(set)
        self._socket_user: dict[WebSocket, UUID] = {}
        self._socket_rooms: dict[WebSocket, set[str]] = defaultdict(set)
        self._rooms: dict[str, set[WebSocket]] = defaultdict(set)
        self._ring_tasks: dict[UUID, asyncio.Task[None]] = {}
        self._duration_tasks: dict[UUID, asyncio.Task[None]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, user_id: UUID) -> None:
        await websocket.accept()
        room = user_signaling_room(user_id)
        async with self._lock:
            self._user_sockets[user_id].add(websocket)
            self._socket_user[websocket] = user_id
            self._rooms[room].add(websocket)
            self._socket_rooms[websocket].add(room)

    async def join_call(self, websocket: WebSocket, call_id: UUID) -> None:
        room = signaling_room(call_id)
        async with self._lock:
            self._rooms[room].add(websocket)
            self._socket_rooms[websocket].add(room)

    async def leave_call(self, websocket: WebSocket, call_id: UUID) -> None:
        room = signaling_room(call_id)
        async with self._lock:
            self._rooms[room].discard(websocket)
            self._socket_rooms[websocket].discard(room)
            if not self._rooms[room]:
                self._rooms.pop(room, None)

    async def disconnect(self, websocket: WebSocket) -> UUID | None:
        async with self._lock:
            user_id = self._socket_user.pop(websocket, None)
            if user_id is not None:
                self._user_sockets[user_id].discard(websocket)
                if not self._user_sockets[user_id]:
                    self._user_sockets.pop(user_id, None)
            for room in self._socket_rooms.pop(websocket, set()):
                self._rooms[room].discard(websocket)
                if not self._rooms[room]:
                    self._rooms.pop(room, None)
            return user_id

    def is_connected(self, user_id: UUID) -> bool:
        return bool(self._user_sockets.get(user_id))

    def connection_count(self, user_id: UUID) -> int:
        return len(self._user_sockets.get(user_id, set()))

    async def _send_many(self, sockets: set[WebSocket], event: SignalingOutgoing) -> None:
        stale: list[WebSocket] = []
        payload = event.model_dump(mode="json")
        for socket in list(sockets):
            try:
                await socket.send_json(payload)
            except (OSError, RuntimeError, WebSocketDisconnect):
                stale.append(socket)
        for socket in stale:
            await self.disconnect(socket)

    async def send_to_user(self, user_id: UUID, event: SignalingOutgoing) -> None:
        await self._send_many(set(self._user_sockets.get(user_id, set())), event)

    async def broadcast_call(
        self,
        call_id: UUID,
        event: SignalingOutgoing,
        *,
        exclude_user_id: UUID | None = None,
    ) -> None:
        sockets = set(self._rooms.get(signaling_room(call_id), set()))
        if exclude_user_id is not None:
            for socket in list(sockets):
                if self._socket_user.get(socket) == exclude_user_id:
                    sockets.discard(socket)
        await self._send_many(sockets, event)

    def schedule_ring_timeout(
        self,
        call_id: UUID,
        timeout_seconds: int,
        handler: TimeoutHandler,
    ) -> None:
        self.cancel_ring_timeout(call_id)

        async def _run() -> None:
            try:
                await asyncio.sleep(timeout_seconds)
                await handler(call_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception(
                    "call_ring_timeout_handler_failed",
                    call_id=str(call_id),
                    error=str(exc),
                )
            finally:
                self._ring_tasks.pop(call_id, None)

        self._ring_tasks[call_id] = asyncio.create_task(_run(), name=f"call-ring-{call_id}")

    def cancel_ring_timeout(self, call_id: UUID) -> None:
        task = self._ring_tasks.pop(call_id, None)
        if task and not task.done():
            task.cancel()

    def schedule_max_duration(
        self,
        call_id: UUID,
        timeout_seconds: int,
        handler: TimeoutHandler,
    ) -> None:
        self.cancel_max_duration(call_id)

        async def _run() -> None:
            try:
                await asyncio.sleep(timeout_seconds)
                await handler(call_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception(
                    "call_max_duration_handler_failed",
                    call_id=str(call_id),
                    error=str(exc),
                )
            finally:
                self._duration_tasks.pop(call_id, None)

        self._duration_tasks[call_id] = asyncio.create_task(
            _run(), name=f"call-duration-{call_id}"
        )

    def cancel_max_duration(self, call_id: UUID) -> None:
        task = self._duration_tasks.pop(call_id, None)
        if task and not task.done():
            task.cancel()


call_manager = CallSignalingManager()
