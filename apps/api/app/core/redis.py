"""Shared async Redis client lifecycle for infrastructure concerns."""

from redis.asyncio import Redis

from app.core.config import Settings

_redis_client: Redis | None = None


def create_redis_client(settings: Settings) -> Redis | None:
    if not settings.redis_url:
        return None

    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=settings.redis_socket_connect_timeout_seconds,
        socket_timeout=settings.redis_socket_timeout_seconds,
        health_check_interval=settings.redis_health_check_interval_seconds,
    )


def get_redis_client(settings: Settings) -> Redis | None:
    global _redis_client

    if _redis_client is None:
        _redis_client = create_redis_client(settings)

    return _redis_client


async def dispose_redis_client() -> None:
    global _redis_client

    if _redis_client is not None:
        await _redis_client.aclose()

    _redis_client = None
