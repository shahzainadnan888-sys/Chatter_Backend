"""Call business logic: legacy chat/group calls and one-to-one WebRTC signaling."""

from __future__ import annotations

import json
import secrets
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.calls.constants import (
    ICE_BUFFER_TTL_SECONDS,
    PRESENCE_OVERRIDE_TTL_SECONDS,
    SESSION_TTL_PADDING_SECONDS,
    ice_buffer_key,
    invite_key,
    max_call_duration_seconds,
    presence_backup_key,
    ring_key,
    ring_timeout_seconds,
    session_key,
    user_active_key,
    user_busy_key,
)
from app.calls.enums import (
    CallEventType,
    CallPresenceState,
    CallStatus,
    CallType,
    SignalingEventType,
)
from app.calls.events import SignalingOutgoing
from app.calls.manager import call_manager
from app.calls.models import Call, CallParticipant
from app.calls.repository import CallRepository
from app.calls.schemas import IceServer, IceServersResponse, StartCallRequest
from app.calls.validators import validate_ice_candidate, validate_network_quality, validate_sdp
from app.core.config import settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.logging import get_logger
from app.notifications.models import NotificationType
from app.notifications.services import NotificationService
from app.users.models import User

logger = get_logger(__name__)

_TERMINAL = {
    CallStatus.REJECTED,
    CallStatus.DECLINED,
    CallStatus.CANCELLED,
    CallStatus.MISSED,
    CallStatus.ENDED,
    CallStatus.FAILED,
}
_LIVE = {CallStatus.RINGING, CallStatus.ACCEPTED, CallStatus.ACTIVE}


class CallService:
    def __init__(self, session: AsyncSession, redis: Redis) -> None:
        self.session = session
        self.redis = redis
        self.repo = CallRepository(session)
        self.notifications = NotificationService(session)

    # ------------------------------------------------------------------ helpers
    async def _call(self, call_id: UUID, *, lock: bool = False) -> Call:
        call = await self.repo.get(call_id, lock=lock)
        if call is None:
            raise NotFoundError("Call not found")
        return call

    async def _require_participant(self, call: Call, user_id: UUID) -> CallParticipant:
        participant = await self.repo.get_participant(call.id, user_id)
        if participant is None:
            raise ForbiddenError("You are not a participant in this call")
        return participant

    async def _active_participant(self, call_id: UUID, user_id: UUID) -> CallParticipant:
        participant = await self.repo.get_participant(call_id, user_id)
        if participant is None or participant.joined_at is None or participant.left_at is not None:
            raise ForbiddenError("You are not an active participant in this call")
        return participant

    async def _emit(
        self,
        user_id: UUID,
        event_type: SignalingEventType,
        *,
        call_id: UUID | None = None,
        payload: dict[str, Any] | None = None,
        sender_id: UUID | None = None,
    ) -> None:
        event = SignalingOutgoing(
            type=event_type,
            call_id=call_id,
            sender_id=sender_id,
            payload=payload or {},
            timestamp=datetime.now(UTC),
        )
        await call_manager.send_to_user(user_id, event)

    async def _emit_call(
        self,
        call_id: UUID,
        event_type: SignalingEventType,
        *,
        payload: dict[str, Any] | None = None,
        sender_id: UUID | None = None,
        exclude_user_id: UUID | None = None,
    ) -> None:
        event = SignalingOutgoing(
            type=event_type,
            call_id=call_id,
            sender_id=sender_id,
            payload=payload or {},
            timestamp=datetime.now(UTC),
        )
        await call_manager.broadcast_call(
            call_id, event, exclude_user_id=exclude_user_id
        )

    async def _redis_set_json(self, key: str, value: dict[str, Any], ttl: int) -> None:
        try:
            await self.redis.setex(key, ttl, json.dumps(value, default=str))
        except (RedisError, RuntimeError) as exc:
            logger.warning("call_redis_set_failed", key=key, error=str(exc))

    async def _redis_get_json(self, key: str) -> dict[str, Any] | None:
        try:
            raw = await self.redis.get(key)
        except (RedisError, RuntimeError) as exc:
            logger.warning("call_redis_get_failed", key=key, error=str(exc))
            return None
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    async def _redis_delete(self, *keys: str) -> None:
        if not keys:
            return
        try:
            await self.redis.delete(*keys)
        except (RedisError, RuntimeError) as exc:
            logger.warning("call_redis_delete_failed", error=str(exc))

    async def _is_user_busy(self, user_id: UUID) -> bool:
        try:
            if await self.redis.exists(user_busy_key(user_id)):
                return True
            if await self.redis.exists(user_active_key(user_id)):
                return True
        except (RedisError, RuntimeError):
            pass
        active = await self.repo.active_for_user(user_id)
        return active is not None

    async def _mark_busy(self, user_id: UUID, call_id: UUID, state: CallPresenceState) -> None:
        ttl = max_call_duration_seconds() + SESSION_TTL_PADDING_SECONDS
        await self._redis_set_json(
            user_busy_key(user_id),
            {"call_id": str(call_id), "state": state.value},
            ttl,
        )
        await self._redis_set_json(
            user_active_key(user_id),
            {"call_id": str(call_id), "state": state.value},
            ttl,
        )
        await self._override_presence(user_id, state)

    async def _override_presence(self, user_id: UUID, state: CallPresenceState) -> None:
        presence_key = f"presence:{user_id}"
        try:
            previous = await self.redis.get(presence_key)
            if previous and not await self.redis.exists(presence_backup_key(user_id)):
                await self.redis.setex(
                    presence_backup_key(user_id),
                    PRESENCE_OVERRIDE_TTL_SECONDS,
                    previous,
                )
            await self.redis.setex(
                presence_key,
                PRESENCE_OVERRIDE_TTL_SECONDS,
                json.dumps(
                    {
                        "user_id": str(user_id),
                        "state": state.value,
                        "online_since": datetime.now(UTC).isoformat(),
                    }
                ),
            )
        except (RedisError, RuntimeError) as exc:
            logger.warning("call_presence_override_failed", user_id=str(user_id), error=str(exc))

    async def _restore_presence(self, user_id: UUID) -> None:
        try:
            backup = await self.redis.get(presence_backup_key(user_id))
            await self.redis.delete(presence_backup_key(user_id), user_busy_key(user_id))
            if backup:
                await self.redis.setex(
                    f"presence:{user_id}",
                    settings.ws_heartbeat_interval * 3,
                    backup,
                )
        except (RedisError, RuntimeError) as exc:
            logger.warning("call_presence_restore_failed", user_id=str(user_id), error=str(exc))

    async def _store_session(self, call: Call, extra: dict[str, Any] | None = None) -> None:
        ttl = max_call_duration_seconds() + SESSION_TTL_PADDING_SECONDS
        payload = {
            "call_id": str(call.id),
            "caller_id": str(call.caller_id),
            "receiver_id": str(call.receiver_id) if call.receiver_id else None,
            "status": call.status.value,
            "call_type": call.type.value,
            "room_id": call.room_id,
            "offer_from": None,
            "answer_from": None,
        }
        if extra:
            payload.update(extra)
        existing = await self._redis_get_json(session_key(call.id))
        if existing:
            for field in ("offer_from", "answer_from"):
                if payload.get(field) is None and existing.get(field):
                    payload[field] = existing[field]
        await self._redis_set_json(session_key(call.id), payload, ttl)
        await self._redis_set_json(
            invite_key(call.id),
            {
                "call_id": str(call.id),
                "caller_id": str(call.caller_id),
                "receiver_id": str(call.receiver_id) if call.receiver_id else None,
            },
            ring_timeout_seconds() + 5,
        )

    async def _cleanup_redis(self, call: Call) -> None:
        keys = [
            session_key(call.id),
            ring_key(call.id),
            invite_key(call.id),
            user_active_key(call.caller_id),
            user_busy_key(call.caller_id),
        ]
        if call.receiver_id:
            keys.extend(
                [
                    user_active_key(call.receiver_id),
                    user_busy_key(call.receiver_id),
                    ice_buffer_key(call.id, call.caller_id),
                    ice_buffer_key(call.id, call.receiver_id),
                ]
            )
        await self._redis_delete(*keys)
        await self._restore_presence(call.caller_id)
        if call.receiver_id:
            await self._restore_presence(call.receiver_id)
        call_manager.cancel_ring_timeout(call.id)
        call_manager.cancel_max_duration(call.id)

    def _peer_id(self, call: Call, user_id: UUID) -> UUID | None:
        if call.caller_id == user_id:
            return call.receiver_id
        if call.receiver_id == user_id:
            return call.caller_id
        return None

    def _client_meta(self, *, ip: str | None = None, device: str | None = None) -> dict[str, Any]:
        meta: dict[str, Any] = {}
        if ip:
            meta["ip"] = ip
        if device:
            meta["device"] = device
        return meta

    @staticmethod
    def _actor_data(user: User) -> dict[str, Any]:
        profile = user.profile
        return {
            "actor_username": user.username,
            "actor_display_name": profile.display_name if profile else None,
            "actor_avatar_url": profile.avatar_url if profile else None,
        }

    @staticmethod
    def _display_name(user: User) -> str:
        profile = user.profile
        return (profile.display_name if profile else None) or user.username

    # ------------------------------------------------------------------ ICE
    def ice_servers(self) -> IceServersResponse:
        servers: list[IceServer] = []
        for url in settings.stun_servers:
            cleaned = url.strip()
            if cleaned:
                servers.append(IceServer(urls=[cleaned]))
        if not servers:
            servers.append(IceServer(urls=["stun:stun.l.google.com:19302"]))
        if settings.turn_url:
            servers.append(
                IceServer(
                    urls=[settings.turn_url],
                    username=settings.turn_username or None,
                    credential=settings.turn_password or None,
                )
            )
        return IceServersResponse(iceServers=servers)

    # ------------------------------------------------------------------ start
    async def start(
        self,
        body: StartCallRequest,
        user: User,
        *,
        ip: str | None = None,
        device: str | None = None,
    ) -> Call:
        if body.receiver_id is not None:
            return await self.start_direct(
                user, body.receiver_id, body.resolved_type(), ip=ip, device=device
            )
        return await self._start_legacy(body, user)

    async def _start_legacy(self, body: StartCallRequest, user: User) -> Call:
        if body.chat_id and not await self.repo.can_access_chat(body.chat_id, user.id):
            raise ForbiddenError("You are not a participant in this chat")
        if body.group_id and not await self.repo.can_access_group(body.group_id, user.id):
            raise ForbiddenError("You are not a member of this group")
        now = datetime.now(UTC)
        call_type = body.resolved_type()
        call = Call(
            chat_id=body.chat_id,
            group_id=body.group_id,
            initiator_id=user.id,
            caller_id=user.id,
            receiver_id=None,
            type=call_type if call_type != CallType.VOICE else CallType.AUDIO,
            status=CallStatus.ACTIVE,
            started_at=now,
            answered_at=now,
            room_id=secrets.token_urlsafe(16),
            is_group_call=body.group_id is not None,
            video_enabled=call_type == CallType.VIDEO,
            participants=[
                CallParticipant(
                    user_id=user.id,
                    joined_at=now,
                    is_video_enabled=call_type == CallType.VIDEO,
                )
            ],
        )
        call = await self.repo.create(call)
        await self.repo.add_event(
            call_id=call.id, event_type=CallEventType.CREATED, user_id=user.id
        )
        await self.session.commit()
        return await self._call(call.id)

    async def start_direct(
        self,
        caller: User,
        receiver_id: UUID,
        call_type: CallType,
        *,
        ip: str | None = None,
        device: str | None = None,
    ) -> Call:
        if receiver_id == caller.id:
            raise ValidationError("You cannot call yourself")
        receiver = await self.repo.is_callable_user(receiver_id)
        if receiver is None:
            raise NotFoundError("Receiver is unavailable")
        if await self.repo.is_blocked_either(caller.id, receiver_id):
            raise ForbiddenError("You cannot call this user")

        if await self._is_user_busy(caller.id):
            raise ConflictError("You are already in a call")
        if await self._is_user_busy(receiver_id):
            await self._emit(
                caller.id,
                SignalingEventType.CALL_BUSY,
                payload={"receiver_id": str(receiver_id)},
            )
            raise ConflictError("Receiver is busy")

        receiver_online = call_manager.is_connected(receiver_id)
        try:
            if not receiver_online and not await self.redis.exists(f"presence:{receiver_id}"):
                receiver_online = False
            elif not receiver_online:
                receiver_online = True
        except (RedisError, RuntimeError):
            pass

        now = datetime.now(UTC)
        call = Call(
            chat_id=None,
            group_id=None,
            initiator_id=caller.id,
            caller_id=caller.id,
            receiver_id=receiver_id,
            type=call_type,
            status=CallStatus.RINGING if receiver_online else CallStatus.MISSED,
            started_at=None,
            room_id=secrets.token_urlsafe(16),
            is_group_call=False,
            video_enabled=call_type == CallType.VIDEO,
            participants=[
                CallParticipant(
                    user_id=caller.id,
                    joined_at=now,
                    is_video_enabled=call_type == CallType.VIDEO,
                ),
                CallParticipant(
                    user_id=receiver_id,
                    joined_at=None,
                    is_video_enabled=call_type == CallType.VIDEO,
                ),
            ],
        )
        if not receiver_online:
            call.ended_at = now
            call.ended_by = caller.id
            call.duration_seconds = 0
            call.failure_reason = "receiver_offline"

        call = await self.repo.create(call)
        await self.repo.add_event(
            call_id=call.id,
            event_type=CallEventType.CREATED,
            user_id=caller.id,
            payload=self._client_meta(ip=ip, device=device),
        )

        if not receiver_online:
            await self.repo.add_event(
                call_id=call.id, event_type=CallEventType.MISSED, user_id=receiver_id
            )
            await self.session.commit()
            logger.info(
                "call_missed_offline",
                call_id=str(call.id),
                caller_id=str(caller.id),
                receiver_id=str(receiver_id),
                ip=ip,
                device=device,
            )
            await self._emit(
                caller.id,
                SignalingEventType.CALL_FAILED,
                call_id=call.id,
                payload={"reason": "receiver_offline"},
            )
            await self.notifications.notify(
                receiver_id,
                type=NotificationType.CALL,
                title=f"Missed call from {self._display_name(caller)}",
                actor_id=caller.id,
                data={
                    "call_id": str(call.id),
                    "status": "missed",
                    "call_type": call.type.value,
                    **self._actor_data(caller),
                },
            )
            return await self._call(call.id)

        await self.repo.add_event(
            call_id=call.id, event_type=CallEventType.RINGING, user_id=receiver_id
        )
        await self.session.commit()
        call = await self._call(call.id)

        await self._store_session(call)
        await self._mark_busy(caller.id, call.id, CallPresenceState.RINGING)
        await self._mark_busy(receiver_id, call.id, CallPresenceState.RINGING)
        try:
            await self.redis.setex(ring_key(call.id), ring_timeout_seconds(), str(call.id))
        except (RedisError, RuntimeError):
            pass

        invite_payload = {
            "call_id": str(call.id),
            "caller_id": str(caller.id),
            "receiver_id": str(receiver_id),
            "call_type": call.type.value,
            "room_id": call.room_id,
            "status": call.status.value,
        }
        await self._emit(
            receiver_id,
            SignalingEventType.CALL_INVITE,
            call_id=call.id,
            sender_id=caller.id,
            payload=invite_payload,
        )
        await self._emit(
            caller.id,
            SignalingEventType.CALL_RINGING,
            call_id=call.id,
            payload=invite_payload,
        )

        call_manager.schedule_ring_timeout(
            call.id, ring_timeout_seconds(), handle_ring_timeout_job
        )
        logger.info(
            "call_started",
            call_id=str(call.id),
            caller_id=str(caller.id),
            receiver_id=str(receiver_id),
            call_type=call.type.value,
            ip=ip,
            device=device,
        )
        return call

    # ------------------------------------------------------------------ accept/reject/cancel/end
    async def accept(
        self, call_id: UUID, user: User, *, ip: str | None = None, device: str | None = None
    ) -> Call:
        call = await self._call(call_id, lock=True)
        if call.receiver_id != user.id:
            raise ForbiddenError("Only the receiver can accept this call")
        if call.status != CallStatus.RINGING:
            raise ConflictError("Call is not ringing")
        now = datetime.now(UTC)
        call.status = CallStatus.ACCEPTED
        call.answered_at = now
        call.started_at = now
        participant = await self.repo.get_participant(call.id, user.id)
        if participant:
            participant.joined_at = now
            participant.left_at = None
        await self.repo.add_event(
            call_id=call.id,
            event_type=CallEventType.ACCEPTED,
            user_id=user.id,
            payload=self._client_meta(ip=ip, device=device),
        )
        await self.session.commit()
        call = await self._call(call.id)
        call_manager.cancel_ring_timeout(call.id)
        await self._store_session(call)
        await self._mark_busy(call.caller_id, call.id, CallPresenceState.IN_CALL)
        await self._mark_busy(user.id, call.id, CallPresenceState.IN_CALL)
        call_manager.schedule_max_duration(
            call.id, max_call_duration_seconds(), handle_max_duration_job
        )
        payload = {
            "call_id": str(call.id),
            "accepted_by": str(user.id),
            "answered_at": now.isoformat(),
        }
        await self._emit(
            call.caller_id,
            SignalingEventType.CALL_ACCEPT,
            call_id=call.id,
            sender_id=user.id,
            payload=payload,
        )
        await self._emit(
            user.id,
            SignalingEventType.CALL_ACCEPT,
            call_id=call.id,
            sender_id=user.id,
            payload=payload,
        )
        logger.info(
            "call_accepted",
            call_id=str(call.id),
            caller_id=str(call.caller_id),
            receiver_id=str(user.id),
            ip=ip,
            device=device,
        )
        return call

    async def reject(
        self, call_id: UUID, user: User, *, reason: str | None = None
    ) -> Call:
        call = await self._call(call_id, lock=True)
        if call.receiver_id != user.id:
            raise ForbiddenError("Only the receiver can reject this call")
        if call.status != CallStatus.RINGING:
            raise ConflictError("Call is not ringing")
        now = datetime.now(UTC)
        call.status = CallStatus.REJECTED
        call.ended_at = now
        call.ended_by = user.id
        call.duration_seconds = 0
        call.failure_reason = reason
        await self.repo.add_event(
            call_id=call.id,
            event_type=CallEventType.REJECTED,
            user_id=user.id,
            payload={"reason": reason} if reason else None,
        )
        await self.session.commit()
        payload = {"call_id": str(call.id), "rejected_by": str(user.id), "reason": reason}
        await self._emit(
            call.caller_id,
            SignalingEventType.CALL_REJECT,
            call_id=call.id,
            sender_id=user.id,
            payload=payload,
        )
        await self.notifications.notify(
            call.caller_id,
            type=NotificationType.CALL,
            title=f"{self._display_name(user)} declined your call",
            actor_id=user.id,
            data={
                "call_id": str(call.id),
                "status": "rejected",
                "reason": reason,
                **self._actor_data(user),
            },
        )
        await self._cleanup_redis(call)
        logger.info(
            "call_rejected",
            call_id=str(call.id),
            caller_id=str(call.caller_id),
            receiver_id=str(user.id),
        )
        return call

    async def cancel(
        self, call_id: UUID, user: User, *, reason: str | None = None
    ) -> Call:
        call = await self._call(call_id, lock=True)
        if call.caller_id != user.id:
            raise ForbiddenError("Only the caller can cancel this call")
        if call.status != CallStatus.RINGING:
            raise ConflictError("Only ringing calls can be cancelled")
        now = datetime.now(UTC)
        call.status = CallStatus.CANCELLED
        call.ended_at = now
        call.ended_by = user.id
        call.duration_seconds = 0
        call.failure_reason = reason
        await self.repo.add_event(
            call_id=call.id,
            event_type=CallEventType.CANCELLED,
            user_id=user.id,
            payload={"reason": reason} if reason else None,
        )
        await self.session.commit()
        payload = {"call_id": str(call.id), "cancelled_by": str(user.id), "reason": reason}
        if call.receiver_id:
            await self._emit(
                call.receiver_id,
                SignalingEventType.CALL_CANCEL,
                call_id=call.id,
                sender_id=user.id,
                payload=payload,
            )
        await self._cleanup_redis(call)
        logger.info(
            "call_cancelled",
            call_id=str(call.id),
            caller_id=str(user.id),
            receiver_id=str(call.receiver_id) if call.receiver_id else None,
        )
        return call

    async def end(
        self, call_id: UUID, user: User, *, reason: str | None = None
    ) -> Call:
        call = await self._call(call_id, lock=True)
        await self._require_participant(call, user.id)
        if call.status in _TERMINAL:
            raise ConflictError("Call has already ended")
        # Legacy: only initiator could end. For 1:1 either party may end once accepted.
        if call.receiver_id is None and call.initiator_id != user.id:
            await self._active_participant(call.id, user.id)
            if call.initiator_id != user.id:
                raise ForbiddenError("Only the call initiator can end the call")
        now = datetime.now(UTC)
        started = call.started_at or call.answered_at
        call.status = CallStatus.ENDED
        call.ended_at = now
        call.ended_by = user.id
        call.duration_seconds = (
            max(0, int((now - started).total_seconds())) if started else 0
        )
        call.video_enabled = False
        call.failure_reason = reason
        for participant in call.participants:
            if participant.joined_at is not None and participant.left_at is None:
                participant.left_at = now
            participant.is_video_enabled = False
            participant.is_screen_sharing = False
        await self.repo.add_event(
            call_id=call.id,
            event_type=CallEventType.ENDED,
            user_id=user.id,
            payload={
                "duration_seconds": call.duration_seconds,
                "reason": reason,
            },
        )
        await self.session.commit()
        payload = {
            "call_id": str(call.id),
            "ended_by": str(user.id),
            "duration_seconds": call.duration_seconds,
            "reason": reason,
        }
        peer = self._peer_id(call, user.id)
        if peer:
            await self._emit(
                peer,
                SignalingEventType.CALL_END,
                call_id=call.id,
                sender_id=user.id,
                payload=payload,
            )
        await self._emit(
            user.id,
            SignalingEventType.CALL_END,
            call_id=call.id,
            sender_id=user.id,
            payload=payload,
        )
        await self._cleanup_redis(call)
        logger.info(
            "call_ended",
            call_id=str(call.id),
            ended_by=str(user.id),
            duration_seconds=call.duration_seconds,
        )
        return call

    # ------------------------------------------------------------------ signaling
    async def handle_sdp_offer(self, user: User, call_id: UUID, sdp: str) -> None:
        call = await self._call(call_id)
        await self._require_participant(call, user.id)
        if call.status not in {CallStatus.RINGING, CallStatus.ACCEPTED, CallStatus.ACTIVE}:
            raise ConflictError("Call is not accepting offers")
        cleaned = validate_sdp(sdp, kind="SDP offer")
        session = await self._redis_get_json(session_key(call.id)) or {}
        if session.get("offer_from") and session["offer_from"] != str(user.id):
            raise ConflictError("Duplicate SDP offer")
        session["offer_from"] = str(user.id)
        await self._store_session(call, session)
        peer = self._peer_id(call, user.id)
        if peer is None:
            raise ValidationError("Call has no peer for SDP offer")
        await self.repo.add_event(
            call_id=call.id,
            event_type=CallEventType.SDP_OFFER,
            user_id=user.id,
        )
        await self.session.commit()
        await self._emit(
            peer,
            SignalingEventType.SDP_OFFER,
            call_id=call.id,
            sender_id=user.id,
            payload={"sdp": cleaned, "call_id": str(call.id)},
        )

    async def handle_sdp_answer(self, user: User, call_id: UUID, sdp: str) -> None:
        call = await self._call(call_id)
        await self._require_participant(call, user.id)
        if call.status not in {CallStatus.ACCEPTED, CallStatus.ACTIVE, CallStatus.RINGING}:
            raise ConflictError("Call is not accepting answers")
        cleaned = validate_sdp(sdp, kind="SDP answer")
        session = await self._redis_get_json(session_key(call.id)) or {}
        if session.get("answer_from") and session["answer_from"] != str(user.id):
            raise ConflictError("Duplicate SDP answer")
        session["answer_from"] = str(user.id)
        if call.status == CallStatus.ACCEPTED:
            call.status = CallStatus.ACTIVE
            await self.session.commit()
        await self._store_session(call, session)
        peer = self._peer_id(call, user.id)
        if peer is None:
            raise ValidationError("Call has no peer for SDP answer")
        await self.repo.add_event(
            call_id=call.id,
            event_type=CallEventType.SDP_ANSWER,
            user_id=user.id,
        )
        await self.session.commit()
        await self._emit(
            peer,
            SignalingEventType.SDP_ANSWER,
            call_id=call.id,
            sender_id=user.id,
            payload={"sdp": cleaned, "call_id": str(call.id)},
        )

    async def handle_ice_candidate(
        self, user: User, call_id: UUID, candidate: dict[str, Any]
    ) -> None:
        call = await self._call(call_id)
        await self._require_participant(call, user.id)
        if call.status in _TERMINAL:
            raise ConflictError("Call has ended")
        cleaned = validate_ice_candidate(candidate)
        peer = self._peer_id(call, user.id)
        if peer is None:
            raise ValidationError("Call has no peer for ICE candidate")
        if not call_manager.is_connected(peer):
            key = ice_buffer_key(call.id, peer)
            buffered = await self._redis_get_json(key) or {"candidates": []}
            candidates = list(buffered.get("candidates") or [])
            candidates.append({"from": str(user.id), **cleaned})
            await self._redis_set_json(
                key, {"candidates": candidates[-50:]}, ICE_BUFFER_TTL_SECONDS
            )
            return
        await self._emit(
            peer,
            SignalingEventType.ICE_CANDIDATE,
            call_id=call.id,
            sender_id=user.id,
            payload={"call_id": str(call.id), "candidate": cleaned},
        )

    async def flush_ice_buffer(self, user: User, call_id: UUID) -> None:
        key = ice_buffer_key(call_id, user.id)
        buffered = await self._redis_get_json(key)
        await self._redis_delete(key)
        if not buffered:
            return
        for item in buffered.get("candidates") or []:
            sender = item.get("from")
            candidate = {
                "candidate": item.get("candidate"),
                "sdpMid": item.get("sdpMid"),
                "sdpMLineIndex": item.get("sdpMLineIndex"),
                "usernameFragment": item.get("usernameFragment"),
            }
            await self._emit(
                user.id,
                SignalingEventType.ICE_CANDIDATE,
                call_id=call_id,
                sender_id=UUID(sender) if sender else None,
                payload={"call_id": str(call_id), "candidate": candidate},
            )

    async def handle_media_event(
        self,
        user: User,
        call_id: UUID,
        event_type: SignalingEventType,
    ) -> Call:
        call = await self._call(call_id)
        participant = await self._active_participant(call.id, user.id)
        if call.status not in {CallStatus.ACCEPTED, CallStatus.ACTIVE}:
            raise ConflictError("Call is not active")
        if event_type == SignalingEventType.MIC_MUTED:
            participant.is_muted = True
        elif event_type == SignalingEventType.MIC_UNMUTED:
            participant.is_muted = False
        elif event_type == SignalingEventType.CAMERA_ENABLED:
            participant.is_video_enabled = True
            call.video_enabled = True
        elif event_type == SignalingEventType.CAMERA_DISABLED:
            participant.is_video_enabled = False
            call.video_enabled = await self.repo.any_video_enabled(call.id)
        elif event_type == SignalingEventType.SCREEN_SHARE_STARTED:
            participant.is_screen_sharing = True
        elif event_type == SignalingEventType.SCREEN_SHARE_STOPPED:
            participant.is_screen_sharing = False
        await self.repo.add_event(
            call_id=call.id,
            event_type=CallEventType.MEDIA_STATE,
            user_id=user.id,
            payload={"event": event_type.value},
        )
        await self.session.commit()
        peer = self._peer_id(call, user.id)
        if peer:
            await self._emit(
                peer,
                event_type,
                call_id=call.id,
                sender_id=user.id,
                payload={"call_id": str(call.id), "user_id": str(user.id)},
            )
        return await self._call(call.id)

    async def handle_network_quality(
        self, user: User, call_id: UUID, payload: dict[str, Any]
    ) -> None:
        call = await self._call(call_id)
        await self._require_participant(call, user.id)
        cleaned = validate_network_quality(payload)
        peer = self._peer_id(call, user.id)
        if peer:
            await self._emit(
                peer,
                SignalingEventType.NETWORK_QUALITY,
                call_id=call.id,
                sender_id=user.id,
                payload={"call_id": str(call.id), **cleaned},
            )

    async def handle_disconnect(self, user_id: UUID) -> None:
        """If the user's last signaling socket drops mid-call, fail/end gracefully."""
        if call_manager.connection_count(user_id) > 0:
            return
        active = await self.repo.active_for_user(user_id)
        if active is None:
            return
        user = await self.repo.get_user(user_id)
        if user is None:
            return
        if active.status == CallStatus.RINGING:
            if active.caller_id == user_id:
                await self.cancel(active.id, user, reason="caller_disconnected")
            else:
                await self.reject(active.id, user, reason="receiver_disconnected")
        else:
            await self.end(active.id, user, reason="websocket_disconnect")

    # ------------------------------------------------------------------ legacy join/mute/video
    async def join(self, call_id: UUID, user: User) -> Call:
        call = await self._call(call_id, lock=True)
        if call.status in _TERMINAL:
            raise ConflictError("This call has ended")
        if call.chat_id and not await self.repo.can_access_chat(call.chat_id, user.id):
            raise ForbiddenError("You are not a participant in this chat")
        if call.group_id and not await self.repo.can_access_group(call.group_id, user.id):
            raise ForbiddenError("You are not a member of this group")
        if call.receiver_id and user.id not in {call.caller_id, call.receiver_id}:
            raise ForbiddenError("You are not a participant in this call")
        now = datetime.now(UTC)
        participant = await self.repo.get_participant(call.id, user.id)
        if participant and participant.left_at is None and participant.joined_at is not None:
            raise ConflictError("You have already joined this call")
        if participant is None:
            self.session.add(
                CallParticipant(call_id=call.id, user_id=user.id, joined_at=now)
            )
        else:
            participant.joined_at = now
            participant.left_at = None
        if call.status == CallStatus.RINGING:
            call.status = CallStatus.ACCEPTED
            call.started_at = now
            call.answered_at = now
        elif call.status == CallStatus.ACCEPTED:
            call.status = CallStatus.ACTIVE
        await self.session.commit()
        return await self._call(call.id)

    async def history(
        self, user: User, *, page: int, page_size: int
    ) -> tuple[list[Call], int]:
        return await self.repo.history(
            user.id, offset=(page - 1) * page_size, limit=page_size
        )

    async def get_call(self, call_id: UUID, user: User) -> Call:
        call = await self._call(call_id)
        await self._require_participant(call, user.id)
        return call

    async def active(self, user: User) -> Call | None:
        return await self.repo.active_for_user(user.id)

    async def delete_call(self, call_id: UUID, user: User) -> None:
        call = await self._call(call_id, lock=True)
        await self._require_participant(call, user.id)
        if call.status in _LIVE:
            await self.end(call_id, user, reason="deleted")
            return
        # Soft-remove: mark participant left if not already (history remains for peer)
        participant = await self.repo.get_participant(call.id, user.id)
        if participant and participant.left_at is None:
            participant.left_at = datetime.now(UTC)
            await self.session.commit()

    async def set_muted(self, call_id: UUID, user: User, *, muted: bool) -> Call:
        event = SignalingEventType.MIC_MUTED if muted else SignalingEventType.MIC_UNMUTED
        return await self.handle_media_event(user, call_id, event)

    async def set_video(self, call_id: UUID, user: User, *, enabled: bool) -> Call:
        event = (
            SignalingEventType.CAMERA_ENABLED
            if enabled
            else SignalingEventType.CAMERA_DISABLED
        )
        return await self.handle_media_event(user, call_id, event)


async def handle_ring_timeout_job(call_id: UUID) -> None:
    """Fresh-session ring timeout worker (safe for asyncio tasks)."""
    from app.database.redis import get_redis
    from app.database.session import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        service = CallService(session, get_redis())
        call = await service.repo.get(call_id, lock=True)
        if call is None or call.status != CallStatus.RINGING:
            return
        now = datetime.now(UTC)
        call.status = CallStatus.MISSED
        call.ended_at = now
        call.duration_seconds = 0
        call.ended_by = None
        await service.repo.add_event(call_id=call.id, event_type=CallEventType.MISSED)
        await session.commit()
        payload = {"call_id": str(call.id), "reason": "timeout"}
        await service._emit(
            call.caller_id,
            SignalingEventType.CALL_TIMEOUT,
            call_id=call.id,
            payload=payload,
        )
        if call.receiver_id:
            await service._emit(
                call.receiver_id,
                SignalingEventType.CALL_TIMEOUT,
                call_id=call.id,
                payload=payload,
            )
            caller_user = await service.repo.get_user(call.caller_id)
            if caller_user is not None:
                await service.notifications.notify(
                    call.receiver_id,
                    type=NotificationType.CALL,
                    title=f"Missed call from {service._display_name(caller_user)}",
                    actor_id=caller_user.id,
                    data={
                        "call_id": str(call.id),
                        "status": "missed",
                        "call_type": call.type.value,
                        **service._actor_data(caller_user),
                    },
                )
        await service._cleanup_redis(call)
        logger.info("call_missed", call_id=str(call.id), caller_id=str(call.caller_id))


async def handle_max_duration_job(call_id: UUID) -> None:
    """Fresh-session max-duration worker."""
    from app.database.redis import get_redis
    from app.database.session import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        service = CallService(session, get_redis())
        call = await service.repo.get(call_id, lock=True)
        if call is None or call.status not in _LIVE:
            return
        user = await service.repo.get_user(call.caller_id)
        if user is None:
            return
        await service.end(call.id, user, reason="max_duration")
