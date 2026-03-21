from redis.asyncio import ConnectionPool, Redis

from app.config import settings

_pool: ConnectionPool | None = None


def _get_pool() -> ConnectionPool:
    """Return the lazily-initialized connection pool."""
    global _pool
    if _pool is None:
        _pool = ConnectionPool.from_url(
            settings.redis_url,
            decode_responses=True,
        )
    return _pool


async def get_redis() -> Redis:
    """Return an async Redis client backed by the shared pool."""
    return Redis(connection_pool=_get_pool())


async def close_redis() -> None:
    """Disconnect the pool and release resources.  Safe to call if never initialized."""
    global _pool
    if _pool is not None:
        await _pool.disconnect()
        _pool = None
