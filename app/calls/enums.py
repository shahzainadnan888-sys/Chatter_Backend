"""Call domain enums."""

from enum import Enum


class CallType(str, Enum):
    AUDIO = "audio"  # legacy chat/group calls
    VOICE = "voice"  # one-to-one voice
    VIDEO = "video"


class CallStatus(str, Enum):
    RINGING = "ringing"
    ACCEPTED = "accepted"
    ACTIVE = "active"  # legacy synonym for an in-progress call
    REJECTED = "rejected"
    DECLINED = "declined"  # legacy synonym for rejected
    CANCELLED = "cancelled"
    MISSED = "missed"
    ENDED = "ended"
    FAILED = "failed"


class CallEventType(str, Enum):
    CREATED = "created"
    RINGING = "ringing"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"
    MISSED = "missed"
    ENDED = "ended"
    FAILED = "failed"
    SDP_OFFER = "sdp_offer"
    SDP_ANSWER = "sdp_answer"
    ICE_CANDIDATE = "ice_candidate"
    MEDIA_STATE = "media_state"
    NETWORK_QUALITY = "network_quality"


class SignalingEventType(str, Enum):
    CALL_INVITE = "CALL_INVITE"
    CALL_RINGING = "CALL_RINGING"
    CALL_ACCEPT = "CALL_ACCEPT"
    CALL_REJECT = "CALL_REJECT"
    CALL_CANCEL = "CALL_CANCEL"
    CALL_END = "CALL_END"
    CALL_BUSY = "CALL_BUSY"
    CALL_TIMEOUT = "CALL_TIMEOUT"
    CALL_FAILED = "CALL_FAILED"
    SDP_OFFER = "SDP_OFFER"
    SDP_ANSWER = "SDP_ANSWER"
    ICE_CANDIDATE = "ICE_CANDIDATE"
    MIC_MUTED = "MIC_MUTED"
    MIC_UNMUTED = "MIC_UNMUTED"
    CAMERA_ENABLED = "CAMERA_ENABLED"
    CAMERA_DISABLED = "CAMERA_DISABLED"
    SCREEN_SHARE_STARTED = "SCREEN_SHARE_STARTED"
    SCREEN_SHARE_STOPPED = "SCREEN_SHARE_STOPPED"
    NETWORK_QUALITY = "NETWORK_QUALITY"
    PING = "PING"
    PONG = "PONG"
    ERROR = "ERROR"


class CallPresenceState(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    BUSY = "busy"
    RINGING = "ringing"
    IN_CALL = "in_call"
