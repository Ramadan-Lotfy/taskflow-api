import logging
from typing import Protocol

from fastapi import Request
from redis.asyncio import Redis

log = logging.getLogger(__name__)


class Cache(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, value: str, ttl: int) -> None: ...
    async def delete(self, key: str) -> None: ...


class RedisCache:
    """Cache-aside helper. Redis failures degrade to cache misses, never to 500s."""

    def __init__(self, client: Redis):
        self.client = client

    async def get(self, key: str) -> str | None:
        try:
            return await self.client.get(key)
        except Exception:
            log.warning("cache get failed for %s", key, exc_info=True)
            return None

    async def set(self, key: str, value: str, ttl: int) -> None:
        try:
            await self.client.set(key, value, ex=ttl)
        except Exception:
            log.warning("cache set failed for %s", key, exc_info=True)

    async def delete(self, key: str) -> None:
        try:
            await self.client.delete(key)
        except Exception:
            log.warning("cache delete failed for %s", key, exc_info=True)


def get_cache(request: Request) -> Cache:
    return request.app.state.cache
