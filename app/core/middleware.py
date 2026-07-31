"""HTTP middleware: request ID, logging, and rate limiting."""

import time
import uuid
from collections.abc import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import settings
from app.core.logging import get_logger
from app.database.redis import get_redis

logger = get_logger(__name__)


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id
        start = time.perf_counter()

        response = await call_next(request)

        duration_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{duration_ms:.2f}"

        logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round(duration_ms, 2),
            request_id=request_id,
            client=request.client.host if request.client else None,
        )
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple Redis-backed sliding window rate limiter."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)
        self.window = settings.rate_limit_window_seconds
        self.limit = settings.rate_limit_requests

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Never rate-limit CORS preflights — a 429 on OPTIONS makes the browser
        # report a generic network/CORS failure for the real request.
        if request.method == "OPTIONS":
            return await call_next(request)
        if request.url.path in {"/health", "/ready", "/docs", "/redoc", "/openapi.json"}:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        key = f"ratelimit:{client_ip}:{request.url.path}"

        try:
            redis = get_redis()
            current = await redis.incr(key)
            if current == 1:
                await redis.expire(key, self.window)
            if current > self.limit:
                from fastapi.responses import JSONResponse

                return JSONResponse(
                    status_code=429,
                    content={
                        "success": False,
                        "error": {
                            "code": "rate_limit_exceeded",
                            "message": f"Rate limit exceeded. Max {self.limit} requests per {self.window}s.",
                        },
                    },
                )
        except Exception as exc:
            logger.warning("rate_limit_skipped", error=str(exc))

        return await call_next(request)
