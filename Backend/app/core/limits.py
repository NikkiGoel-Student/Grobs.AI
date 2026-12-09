"""
Rate limiting in Redis (P5.7): fixed one-minute windows shared by every worker process. When Redis is
unreachable requests pass and an error is logged: an outage of the limiter must not take the API down.
"""
import time
from typing import Optional

import redis.asyncio as aioredis

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)
_client: Optional[aioredis.Redis] = None
_loop = None


def _redis() -> aioredis.Redis:
    global _client, _loop
    import asyncio
    loop = asyncio.get_running_loop()
    if _client is None or _loop is not loop:
        _client, _loop = aioredis.Redis.from_url(settings.REDIS_URL, socket_timeout=1, socket_connect_timeout=1), loop
    return _client


async def allow(key: str, limit: int, window: int = 60) -> bool:
    if not settings.REDIS_URL or limit <= 0:
        return True
    name = f"grobs:rl:{key}:{int(time.time() // window)}"
    try:
        async with _redis().pipeline(transaction=True) as pipe:
            count, _ = await pipe.incr(name).expire(name, window + 5).execute()
        return count <= limit
    except Exception as exc:
        logger.error(f"Rate limiter unavailable: {type(exc).__name__}")
        return True
