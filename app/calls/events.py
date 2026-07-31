"""WebRTC signaling event schemas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator

from app.calls.enums import CallType, SignalingEventType


class SignalingEnvelope(BaseModel):
    type: SignalingEventType
    call_id: UUID | None = None
    request_id: str | None = Field(default=None, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


class SignalingOutgoing(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    type: SignalingEventType
    call_id: UUID | None = None
    sender_id: UUID | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CallInvitePayload(BaseModel):
    receiver_id: UUID
    call_type: Literal["voice", "video"] = "voice"


class CallInviteResponsePayload(BaseModel):
    call_id: UUID
    caller_id: UUID
    receiver_id: UUID
    call_type: CallType
    room_id: str
    status: str = "ringing"


class SdpOfferPayload(BaseModel):
    sdp: str = Field(min_length=1, max_length=256_000)
    call_id: UUID


class SdpAnswerPayload(BaseModel):
    sdp: str = Field(min_length=1, max_length=256_000)
    call_id: UUID


class IceCandidatePayload(BaseModel):
    call_id: UUID
    candidate: dict[str, Any]


class CallActionPayload(BaseModel):
    call_id: UUID
    reason: str | None = Field(default=None, max_length=255)


class NetworkQualityPayload(BaseModel):
    call_id: UUID
    level: Literal["excellent", "good", "fair", "poor", "lost"] | None = None
    rtt_ms: float | None = None
    packet_loss: float | None = None
    bitrate_kbps: float | None = None

    @field_validator("packet_loss")
    @classmethod
    def _packet_loss_range(cls, value: float | None) -> float | None:
        if value is not None and (value < 0 or value > 100):
            raise ValueError("packet_loss must be between 0 and 100")
        return value


class MediaStatePayload(BaseModel):
    call_id: UUID
