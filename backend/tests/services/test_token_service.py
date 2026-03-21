import time
import uuid

import pytest
from unittest.mock import AsyncMock

from app.services.token_service import blacklist_user_tokens, is_token_blacklisted


@pytest.fixture
def mock_redis():
    r = AsyncMock()
    r.get = AsyncMock(return_value=None)
    r.set = AsyncMock()
    return r


@pytest.mark.anyio
async def test_token_not_blacklisted_by_default(mock_redis):
    result = await is_token_blacklisted(mock_redis, uuid.uuid4(), time.time())
    assert result is False


@pytest.mark.anyio
async def test_token_blacklisted_after_revoke(mock_redis):
    now = time.time()
    mock_redis.get = AsyncMock(return_value=str(now))
    assert await is_token_blacklisted(mock_redis, uuid.uuid4(), now - 10) is True
    assert await is_token_blacklisted(mock_redis, uuid.uuid4(), now + 10) is False


@pytest.mark.anyio
async def test_blacklist_user_tokens_sets_key(mock_redis):
    user_id = uuid.uuid4()
    await blacklist_user_tokens(mock_redis, user_id)
    mock_redis.set.assert_called_once()
    key = mock_redis.set.call_args[0][0]
    assert str(user_id) in key
