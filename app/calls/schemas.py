"""Call HTTP request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.calls.enums import CallStatus, CallType
from app.utils.schemas import ORMModel


class StartCallRequest(BaseModel):
    """Supports legacy chat/group start and one-to-one WebRTC start."""

    chat_id: UUID | None = None
    group_id: UUID | None = None
    receiver_id: UUID | None = None
    type: CallType | None = None
    call_type: Literal["voice", "video"] | None = None

    @model_validator(mode="after")
    def require_single_target(self) -> StartCallRequest:
        targets = [self.chat_id, self.group_id, self.receiver_id]
        if sum(value is not None for value in targets) != 1:
            raise ValueError("Exactly one of chat_id, group_id, or receiver_id is required")
        if self.receiver_id is not None and self.call_type is None and self.type is None:
            self.call_type = "voice"
        if (self.chat_id is not None or self.group_id is not None) and self.type is None:
            self.type = CallType.AUDIO
        return self

    def resolved_type(self) -> CallType:
        if self.receiver_id is not None:
            if self.call_type == "video" or self.type == CallType.VIDEO:
                return CallType.VIDEO
            return CallType.VOICE
        assert self.type is not None
        return self.type


class CallActionRequest(BaseModel):
    call_id: UUID
    reason: str | None = Field(default=None, max_length=255)


class CallParticipantResponse(ORMModel):
    id: UUID
    user_id: UUID
    joined_at: datetime | None
    left_at: datetime | None
    is_muted: bool
    is_video_enabled: bool
    is_screen_sharing: bool = False


class CallResponse(ORMModel):
    id: UUID
    chat_id: UUID | None
    group_id: UUID | None
    initiator_id: UUID
    caller_id: UUID
    receiver_id: UUID | None = None
    type: CallType
    status: CallStatus
    started_at: datetime | None
    answered_at: datetime | None = None
    ended_at: datetime | None
    duration_seconds: int | None
    ended_by: UUID | None = None
    room_id: str
    is_group_call: bool
    video_enabled: bool
    failure_reason: str | None = None
    participants: list[CallParticipantResponse]
    created_at: datetime
    updated_at: datetime | None = None


class IceServer(BaseModel):
    urls: list[str] | str
    username: str | None = None
    credential: str | None = None


class IceServersResponse(BaseModel):
    iceServers: list[IceServer]


class ActiveCallResponse(BaseModel):
    success: bool = True
    call: CallResponse | None = None


class CallHistoryResponse(BaseModel):
    success: bool = True
    data: list[CallResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


class CallDeleteResponse(BaseModel):
    success: bool = True
    message: str = "Call removed"


class SignalingStateSnapshot(BaseModel):
    call_id: UUID
    status: CallStatus
    caller_id: UUID
    receiver_id: UUID | None
    offer_from: UUID | None = None
    answer_from: UUID | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
