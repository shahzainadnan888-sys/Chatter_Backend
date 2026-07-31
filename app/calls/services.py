"""Backward-compatible re-export of CallService."""

from app.calls.service import CallService, handle_max_duration_job, handle_ring_timeout_job

__all__ = ["CallService", "handle_max_duration_job", "handle_ring_timeout_job"]
