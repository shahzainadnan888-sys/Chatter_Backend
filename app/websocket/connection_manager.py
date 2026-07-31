"""In-process WebSocket connection and room manager."""

import asyncio
from collections import defaultdict
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect

from app.websocket.schemas import WebSocketEvent


class ConnectionManager:
    def __init__(self) -> None:
        self.user_connections: dict[UUID, set[WebSocket]] = defaultdict(set)
        self.rooms: dict[str, set[WebSocket]] = defaultdict(set)
        self.connection_users: dict[WebSocket, UUID] = {}
        self.connection_rooms: dict[WebSocket, set[str]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, user_id: UUID, rooms: set[str] | None = None) -> None:
        await websocket.accept()
        async with self._lock:
            self.user_connections[user_id].add(websocket)
            self.connection_users[websocket] = user_id
            for room in rooms or set():
                self.rooms[room].add(websocket)
                self.connection_rooms[websocket].add(room)

    async def join_room(self, websocket: WebSocket, room: str) -> None:
        async with self._lock:
            self.rooms[room].add(websocket)
            self.connection_rooms[websocket].add(room)

    async def leave_room(self, websocket: WebSocket, room: str) -> None:
        async with self._lock:
            self.rooms[room].discard(websocket)
            self.connection_rooms[websocket].discard(room)
            if not self.rooms[room]:
                self.rooms.pop(room, None)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            user_id = self.connection_users.pop(websocket, None)
            if user_id is not None:
                self.user_connections[user_id].discard(websocket)
                if not self.user_connections[user_id]:
                    self.user_connections.pop(user_id, None)
            for room in self.connection_rooms.pop(websocket, set()):
                self.rooms[room].discard(websocket)
                if not self.rooms[room]:
                    self.rooms.pop(room, None)

    async def _send_many(self, connections: set[WebSocket], event: WebSocketEvent) -> None:
        stale: list[WebSocket] = []
        data = event.model_dump(mode="json")
        for connection in list(connections):
            try:
                await connection.send_json(data)
            except (OSError, RuntimeError, WebSocketDisconnect):
                stale.append(connection)
        for connection in stale:
            await self.disconnect(connection)

    async def send_to_user(self, user_id: UUID, event: WebSocketEvent) -> None:
        await self._send_many(set(self.user_connections.get(user_id, set())), event)

    async def broadcast_room(
        self, room: str, event: WebSocketEvent, exclude: WebSocket | None = None
    ) -> None:
        connections = set(self.rooms.get(room, set()))
        if exclude:
            connections.discard(exclude)
        await self._send_many(connections, event)

    async def broadcast_all(self, event: WebSocketEvent) -> None:
        await self._send_many(set(self.connection_users), event)

    def user_connection_count(self, user_id: UUID) -> int:
        return len(self.user_connections.get(user_id, set()))


manager = ConnectionManager()
