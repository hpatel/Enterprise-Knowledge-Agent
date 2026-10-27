"""Redis client and utilities for caching, sessions, and pub/sub."""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import redis.asyncio as redis
from redis.asyncio import Redis
from redis.asyncio.client import PubSub

from app.core.config import Settings, get_settings


class RedisClient:
    """Async Redis client wrapper with connection pooling."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._pool: redis.ConnectionPool | None = None
        self._client: Redis | None = None

    @property
    def client(self) -> Redis:
        """Get or create the Redis client."""
        if self._client is None:
            if self._pool is None:
                self._pool = redis.ConnectionPool.from_url(
                    self.settings.redis_url,
                    max_connections=20,
                    decode_responses=True,
                )
            self._client = Redis(connection_pool=self._pool)
        return self._client

    async def close(self) -> None:
        """Close the Redis connection pool."""
        if self._client:
            await self._client.close()
        if self._pool:
            await self._pool.disconnect()

    async def health_check(self) -> bool:
        """Check if Redis is accessible."""
        try:
            return await self.client.ping()
        except Exception:
            return False

    async def get(self, key: str) -> str | None:
        """Get a string value by key."""
        return await self.client.get(key)

    async def set(
        self,
        key: str,
        value: str,
        expire: int | None = None,
    ) -> bool:
        """Set a string value with optional expiration (seconds)."""
        return await self.client.set(key, value, ex=expire)

    async def delete(self, *keys: str) -> int:
        """Delete one or more keys."""
        return await self.client.delete(*keys)

    async def exists(self, *keys: str) -> int:
        """Check if keys exist."""
        return await self.client.exists(*keys)

    async def expire(self, key: str, seconds: int) -> bool:
        """Set expiration on a key."""
        return await self.client.expire(key, seconds)

    async def ttl(self, key: str) -> int:
        """Get the time to live for a key in seconds."""
        return await self.client.ttl(key)

    async def json_set(self, key: str, path: str, value: Any) -> bool:
        """Set a JSON value at a path using RedisJSON."""
        return await self.client.json().set(key, path, value)

    async def json_get(self, key: str, path: str | None = None) -> Any:
        """Get a JSON value from RedisJSON."""
        return await self.client.json().get(key, path)

    async def json_delete(self, key: str, path: str) -> int:
        """Delete a JSON value at a path using RedisJSON."""
        return await self.client.json().delete(key, path)

    async def get_json(self, key: str, model: type | None = None) -> Any:
        """Get a JSON value and optionally parse it into a Pydantic model."""
        data = await self.client.get(key)
        if data is None:
            return None
        parsed = json.loads(data)
        if model is not None:
            return model.model_validate(parsed)
        return parsed

    async def set_json(
        self,
        key: str,
        value: Any,
        expire: int | None = None,
    ) -> bool:
        """Set a JSON-serialized value with optional expiration."""
        if hasattr(value, "model_dump"):
            value = value.model_dump()
        return await self.client.set(key, json.dumps(value), ex=expire)

    async def set_session(
        self,
        session_id: str,
        data: dict[str, Any],
        expire: int = 3600,
    ) -> bool:
        """Store session data with expiration."""
        return await self.set_json(f"session:{session_id}", data, expire=expire)

    async def get_session(self, session_id: str) -> dict[str, Any] | None:
        """Retrieve session data."""
        return await self.get_json(f"session:{session_id}")

    async def delete_session(self, session_id: str) -> int:
        """Delete a session."""
        return await self.delete(f"session:{session_id}")

    async def increment_rate_limit(
        self,
        key: str,
        window_seconds: int,
        limit: int,
    ) -> tuple[int, bool]:
        """Increment a rate limit counter and return (count, allowed)."""
        redis_key = f"ratelimit:{key}"
        pipe = self.client.pipeline()
        pipe.incr(redis_key)
        pipe.expire(redis_key, window_seconds)
        results = await pipe.execute()
        current = results[0]
        return current, current <= limit

    @asynccontextmanager
    async def subscribe(self, *channels: str) -> AsyncGenerator[PubSub, None]:
        """Subscribe to channels and yield a PubSub object."""
        pubsub = self.client.pubsub()
        try:
            await pubsub.subscribe(*channels)
            yield pubsub
        finally:
            await pubsub.unsubscribe(*channels)
            await pubsub.close()

    async def publish(self, channel: str, message: Any) -> int:
        """Publish a message to a channel."""
        if not isinstance(message, str):
            message = json.dumps(message)
        return await self.client.publish(channel, message)

    async def info(self, section: str | None = None) -> dict[str, Any]:
        """Get Redis server information."""
        return await self.client.info(section)

    async def blacklist_token(self, token: str, expire: int) -> bool:
        """Add a token to the blacklist."""
        key = f"blacklist:{token}"
        return await self.client.set(key, "1", ex=expire)

    async def is_token_blacklisted(self, token: str) -> bool:
        """Check if a token is blacklisted."""
        return await self.client.exists(f"blacklist:{token}") > 0


_redis_client: RedisClient | None = None


def get_redis_client() -> RedisClient:
    """Get the global Redis client instance."""
    global _redis_client
    if _redis_client is None:
        _redis_client = RedisClient(get_settings())
    return _redis_client


async def init_redis(settings: Settings) -> RedisClient:
    """Initialize the global Redis client."""
    global _redis_client
    _redis_client = RedisClient(settings)
    await _redis_client.health_check()
    return _redis_client


async def close_redis() -> None:
    """Close the global Redis client."""
    global _redis_client
    if _redis_client:
        await _redis_client.close()
        _redis_client = None
