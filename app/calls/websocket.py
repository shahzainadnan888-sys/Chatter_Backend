"""Dedicated WebRTC signaling WebSocket at /ws/calls."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.calls.enums import SignalingEventType
from app.calls.events import (
    CallActionPayload,
    CallInvitePayload,
    IceCandidatePayload,
    MediaStatePayload,
    NetworkQualityPayload,
    SdpAnswerPayload,
    SdpOfferPayload,
    SignalingEnvelope,
    SignalingOutgoing,
)
from app.calls.manager import call_manager
from app.calls.schemas import StartCallRequest
from app.calls.service import CallService
from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.database.redis import get_redis
from app.users.models import User
from app.websocket.auth import authenticate_websocket

logger = get_logger(__name__)


async def _send_error(
    websocket: WebSocket,
    message: str,
    *,
    code: str = "signaling_error",
    call_id: UUID | None = None,
) -> None:
    event = SignalingOutgoing(
        type=SignalingEventType.ERROR,
        call_id=call_id,
        payload={"code": code, "message": message},
    )
    await websocket.send_json(event.model_dump(mode="json"))


async def calls_signaling_socket(websocket: WebSocket, session: AsyncSession) -> None:
    """JWT-authenticated one-to-one WebRTC signaling socket."""
    user = await authenticate_websocket(websocket, session)
    if user is None:
        return

    service = CallService(session, get_redis())
    await call_manager.connect(websocket, user.id)
    logger.info("call_signaling_connected", user_id=str(user.id))

    active = await service.active(user)
    if active is not None:
        await call_manager.join_call(websocket, active.id)
        await service.flush_ice_buffer(user, active.id)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                envelope = SignalingEnvelope.model_validate_json(raw)
            except (PydanticValidationError, json.JSONDecodeError):
                await _send_error(websocket, "Invalid signaling event")
                continue

            try:
                await _dispatch(service, websocket, user, envelope)
            except AppException as exc:
                await _send_error(
                    websocket,
                    exc.message,
                    code=exc.code,
                    call_id=envelope.call_id,
                )
            except Exception as exc:
                logger.exception(
                    "call_signaling_handler_failed",
                    user_id=str(user.id),
                    event=envelope.type.value,
                    error=str(exc),
                )
                await _send_error(websocket, "Unexpected signaling error", call_id=envelope.call_id)
    except WebSocketDisconnect:
        logger.info("call_signaling_disconnected", user_id=str(user.id))
    finally:
        await call_manager.disconnect(websocket)
        try:
            await service.handle_disconnect(user.id)
        except Exception as exc:  # noqa: BLE001 - disconnect cleanup must never raise
            logger.warning(
                "call_disconnect_cleanup_failed",
                user_id=str(user.id),
                error=str(exc),
            )


async def _dispatch(
    service: CallService,
    websocket: WebSocket,
    user: User,
    envelope: SignalingEnvelope,
) -> None:
    event = envelope.type
    payload = envelope.payload

    if event == SignalingEventType.PING:
        await websocket.send_json(
            SignalingOutgoing(
                type=SignalingEventType.PONG,
                sender_id=user.id,
                call_id=envelope.call_id,
            ).model_dump(mode="json")
        )
        return

    if event == SignalingEventType.CALL_INVITE:
        body = CallInvitePayload.model_validate(payload)
        call_type = "video" if body.call_type == "video" else "voice"
        call = await service.start(
            StartCallRequest(receiver_id=body.receiver_id, call_type=call_type),
            user,
        )
        await call_manager.join_call(websocket, call.id)
        return

    if event == SignalingEventType.CALL_ACCEPT:
        action = CallActionPayload.model_validate({**payload, "call_id": payload.get("call_id") or envelope.call_id})
        call = await service.accept(action.call_id, user)
        await call_manager.join_call(websocket, call.id)
        await service.flush_ice_buffer(user, call.id)
        return

    if event == SignalingEventType.CALL_REJECT:
        action = _action(payload, envelope.call_id)
        await service.reject(action.call_id, user, reason=action.reason)
        return

    if event == SignalingEventType.CALL_CANCEL:
        action = _action(payload, envelope.call_id)
        await service.cancel(action.call_id, user, reason=action.reason)
        return

    if event == SignalingEventType.CALL_END:
        action = _action(payload, envelope.call_id)
        await service.end(action.call_id, user, reason=action.reason)
        return

    if event == SignalingEventType.SDP_OFFER:
        offer = SdpOfferPayload.model_validate(
            {**payload, "call_id": payload.get("call_id") or envelope.call_id}
        )
        await call_manager.join_call(websocket, offer.call_id)
        await service.handle_sdp_offer(user, offer.call_id, offer.sdp)
        return

    if event == SignalingEventType.SDP_ANSWER:
        answer = SdpAnswerPayload.model_validate(
            {**payload, "call_id": payload.get("call_id") or envelope.call_id}
        )
        await call_manager.join_call(websocket, answer.call_id)
        await service.handle_sdp_answer(user, answer.call_id, answer.sdp)
        return

    if event == SignalingEventType.ICE_CANDIDATE:
        ice = IceCandidatePayload.model_validate(
            {**payload, "call_id": payload.get("call_id") or envelope.call_id}
        )
        await service.handle_ice_candidate(user, ice.call_id, ice.candidate)
        return

    if event in {
        SignalingEventType.MIC_MUTED,
        SignalingEventType.MIC_UNMUTED,
        SignalingEventType.CAMERA_ENABLED,
        SignalingEventType.CAMERA_DISABLED,
        SignalingEventType.SCREEN_SHARE_STARTED,
        SignalingEventType.SCREEN_SHARE_STOPPED,
    }:
        media = MediaStatePayload.model_validate(
            {**payload, "call_id": payload.get("call_id") or envelope.call_id}
        )
        await service.handle_media_event(user, media.call_id, event)
        return

    if event == SignalingEventType.NETWORK_QUALITY:
        quality = NetworkQualityPayload.model_validate(
            {**payload, "call_id": payload.get("call_id") or envelope.call_id}
        )
        await service.handle_network_quality(
            user,
            quality.call_id,
            quality.model_dump(exclude={"call_id"}),
        )
        return

    await _send_error(websocket, f"Unsupported event type: {event.value}", call_id=envelope.call_id)


def _action(payload: dict[str, Any], call_id: UUID | None) -> CallActionPayload:
    return CallActionPayload.model_validate(
        {**payload, "call_id": payload.get("call_id") or call_id}
    )
