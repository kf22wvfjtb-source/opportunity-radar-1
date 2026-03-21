"""Tests for FallbackProvider.analyze_stream()."""

import pytest
from unittest.mock import MagicMock

from app.llm.fallback_provider import FallbackProvider


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _make_provider(chunks=None, error_at=None):
    """Create a mock LLM provider with controllable streaming behavior.

    chunks: list of strings to yield
    error_at: raise after yielding this many chunks (None = no error)
    """
    provider = MagicMock()

    async def stream(*args, **kwargs):
        for i, chunk in enumerate(chunks or []):
            if error_at is not None and i == error_at:
                raise ConnectionError("provider down")
            yield chunk
        if error_at is not None and error_at >= len(chunks or []):
            raise ConnectionError("provider down")

    provider.analyze_stream = stream
    return provider


@pytest.mark.anyio
async def test_primary_succeeds():
    """When primary works, fallback is never called."""
    primary = _make_provider(chunks=["hello", " world"])
    fallback = _make_provider(chunks=["fallback"])

    fp = FallbackProvider(primary, fallback)
    result = [chunk async for chunk in fp.analyze_stream("test")]

    assert result == ["hello", " world"]


@pytest.mark.anyio
async def test_fallback_on_pre_token_failure():
    """If primary fails before any tokens, switch to fallback."""
    primary = _make_provider(chunks=[], error_at=0)
    fallback = _make_provider(chunks=["fallback", " result"])

    fp = FallbackProvider(primary, fallback)
    result = [chunk async for chunk in fp.analyze_stream("test")]

    assert result == ["fallback", " result"]


@pytest.mark.anyio
async def test_mid_stream_failure_raises():
    """If primary fails after yielding tokens, error propagates (can't recover)."""
    primary = _make_provider(chunks=["partial"], error_at=1)
    fallback = _make_provider(chunks=["should not reach"])

    fp = FallbackProvider(primary, fallback)
    with pytest.raises(ConnectionError):
        _ = [chunk async for chunk in fp.analyze_stream("test")]
