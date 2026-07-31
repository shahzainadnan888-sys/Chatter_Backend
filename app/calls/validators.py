"""SDP / ICE payload validators for signaling."""

from __future__ import annotations

from typing import Any

from app.core.exceptions import ValidationError


def validate_sdp(sdp: str | None, *, kind: str) -> str:
    if not isinstance(sdp, str) or not sdp.strip():
        raise ValidationError(f"Invalid {kind}: SDP is required")
    cleaned = sdp.strip()
    if len(cleaned) > 256_000:
        raise ValidationError(f"Invalid {kind}: SDP payload is too large")
    if "v=0" not in cleaned:
        raise ValidationError(f"Invalid {kind}: SDP must contain a session description")
    return cleaned


def validate_ice_candidate(candidate: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(candidate, dict):
        raise ValidationError("Invalid ICE candidate payload")
    candidate_str = candidate.get("candidate")
    if candidate_str is not None and not isinstance(candidate_str, str):
        raise ValidationError("Invalid ICE candidate string")
    if isinstance(candidate_str, str) and len(candidate_str) > 8_192:
        raise ValidationError("ICE candidate is too large")
    sdp_mid = candidate.get("sdpMid")
    if sdp_mid is not None and not isinstance(sdp_mid, str):
        raise ValidationError("Invalid ICE sdpMid")
    sdp_m_line_index = candidate.get("sdpMLineIndex")
    if sdp_m_line_index is not None and not isinstance(sdp_m_line_index, int):
        raise ValidationError("Invalid ICE sdpMLineIndex")
    return {
        "candidate": candidate_str,
        "sdpMid": sdp_mid,
        "sdpMLineIndex": sdp_m_line_index,
        "usernameFragment": candidate.get("usernameFragment"),
    }


def validate_network_quality(payload: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValidationError("Invalid network quality payload")
    level = payload.get("level")
    if level is not None and level not in {"excellent", "good", "fair", "poor", "lost"}:
        raise ValidationError("Invalid network quality level")
    rtt_ms = payload.get("rtt_ms")
    if rtt_ms is not None and (not isinstance(rtt_ms, (int, float)) or rtt_ms < 0):
        raise ValidationError("Invalid rtt_ms")
    packet_loss = payload.get("packet_loss")
    if packet_loss is not None and (
        not isinstance(packet_loss, (int, float)) or packet_loss < 0 or packet_loss > 100
    ):
        raise ValidationError("Invalid packet_loss")
    return {
        "level": level,
        "rtt_ms": rtt_ms,
        "packet_loss": packet_loss,
        "bitrate_kbps": payload.get("bitrate_kbps"),
    }
