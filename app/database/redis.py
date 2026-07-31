"""Redis client for OTP, presence, rate limiting, and caching."""

from urllib.parse import urlparse, urlunparse

from redis.asyncio import Redis

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_redis: Redis | None = None


def _normalize_redis_url(url: str) -> str:
    """Upstash and similar hosted Redis require TLS (rediss://)."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "redis" and ("upstash.io" in host or "amazonaws.com" in host):
        return urlunparse(parsed._replace(scheme="rediss"))
    return url


def get_redis() -> Redis:
    global _redis
    if _redis is None:
        raise RuntimeError("Redis has not been initialized. Call init_redis() first.")
    return _redis


async def init_redis() -> Redis:
    global _redis
    url = _normalize_redis_url(settings.redis_url)
    _redis = Redis.from_url(
        url,
        encoding="utf-8",
        decode_responses=True,
        socket_connect_timeout=10,
        socket_timeout=10,
        health_check_interval=30,
        retry_on_timeout=True,
    )
    await _redis.ping()
    logger.info("redis_connected", host=urlparse(url).hostname)
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None
        logger.info("redis_disconnected")
