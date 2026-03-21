import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException
from app.rate_limit import check_rate_limit


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _mock_redis(count: int):
    """Create a mock Redis client with a pipeline returning the given count."""
    r = MagicMock()
    pipe = MagicMock()
    pipe.execute = AsyncMock(return_value=[None, None, count, None])
    r.pipeline.return_value = pipe
    return r


@pytest.mark.anyio
async def test_rate_limit_allows_under_limit():
    r = _mock_redis(count=3)
    await check_rate_limit(r, "test:key", 5, 300)  # should not raise


@pytest.mark.anyio
async def test_rate_limit_blocks_over_limit():
    r = _mock_redis(count=11)
    with pytest.raises(HTTPException) as exc_info:
        await check_rate_limit(r, "test:key", 10, 300)
    assert exc_info.value.status_code == 429
