from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.redis import close_redis, get_redis, _get_pool


@pytest.fixture(autouse=True)
def _reset_pool():
    """Reset the global pool before each test."""
    import app.redis as redis_mod
    redis_mod._pool = None
    yield
    redis_mod._pool = None


def test_get_pool_creates_pool():
    """_get_pool creates a ConnectionPool on first call."""
    pool = _get_pool()
    assert pool is not None


def test_get_pool_returns_same_instance():
    """_get_pool returns the same pool on subsequent calls (singleton)."""
    pool1 = _get_pool()
    pool2 = _get_pool()
    assert pool1 is pool2


@pytest.mark.anyio
async def test_get_redis_returns_client():
    """get_redis returns a Redis client with the shared pool."""
    client = await get_redis()
    assert client is not None
    assert client.connection_pool is _get_pool()


@pytest.mark.anyio
async def test_close_redis_disconnects_pool():
    """close_redis disconnects the pool and resets it to None."""
    import app.redis as redis_mod

    # Initialize the pool
    _get_pool()
    assert redis_mod._pool is not None

    # Mock disconnect to avoid needing a real Redis
    redis_mod._pool = MagicMock()
    redis_mod._pool.disconnect = AsyncMock()

    await close_redis()

    assert redis_mod._pool is None


@pytest.mark.anyio
async def test_close_redis_noop_when_not_initialized():
    """close_redis is safe to call when pool was never created."""
    import app.redis as redis_mod
    assert redis_mod._pool is None
    await close_redis()  # should not raise
    assert redis_mod._pool is None
