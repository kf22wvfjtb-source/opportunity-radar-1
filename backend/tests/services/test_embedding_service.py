"""Tests for EmbeddingService — async embedding generation."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest

from app.services.embedding_service import EmbeddingService


def _make_opportunity(title="Test Opp", one_liner="A test", pain_description="Pain", category="SaaS"):
    """Create a mock Opportunity ORM object."""
    opp = MagicMock()
    opp.id = uuid.uuid4()
    opp.title = title
    opp.one_liner = one_liner
    opp.pain_description = pain_description
    opp.category = category
    return opp


def _make_service(provider=None, repo=None):
    """Create an EmbeddingService with mocked dependencies."""
    if provider is None:
        provider = MagicMock()
        provider.embed = AsyncMock(return_value=np.array([[0.1] * 1024], dtype=np.float32))
        provider._model = "text-embedding-v4"

    if repo is None:
        repo = MagicMock()
        repo.build_source_text = MagicMock(return_value="Test Opp\nA test\nPain\nSaaS")
        repo.compute_hash = MagicMock(return_value="abc123hash")
        repo.get_by_opportunity_id = AsyncMock(return_value=None)
        repo.upsert = AsyncMock()

    return EmbeddingService(embedding_provider=provider, embedding_repo=repo), provider, repo


@pytest.mark.anyio
async def test_generate_for_opportunities():
    """3 opportunities: embed called once with 3 texts, upsert called 3 times."""
    opps = [_make_opportunity(title=f"Opp {i}") for i in range(3)]
    service, provider, repo = _make_service()

    # Provider returns 3 embeddings
    provider.embed = AsyncMock(
        return_value=np.array([[0.1] * 1024] * 3, dtype=np.float32)
    )

    result = await service.generate_for_opportunities(opps)

    assert result == 3
    # embed called once with all 3 texts
    provider.embed.assert_awaited_once()
    texts_arg = provider.embed.call_args[0][0]
    assert len(texts_arg) == 3
    # upsert called 3 times (once per opportunity)
    assert repo.upsert.await_count == 3


@pytest.mark.anyio
async def test_generate_skips_unchanged():
    """Existing embedding with matching hash -> embed not called, returns 0."""
    opp = _make_opportunity()
    service, provider, repo = _make_service()

    source_text = "Test Opp\nA test\nPain\nSaaS"
    text_hash = "abc123hash"
    repo.build_source_text.return_value = source_text
    repo.compute_hash.return_value = text_hash

    # Simulate existing embedding with same hash
    existing_embedding = MagicMock()
    existing_embedding.source_text_hash = text_hash
    repo.get_by_opportunity_id = AsyncMock(return_value=existing_embedding)

    result = await service.generate_for_opportunities([opp])

    assert result == 0
    provider.embed.assert_not_awaited()
    repo.upsert.assert_not_awaited()


@pytest.mark.anyio
async def test_generate_empty_list():
    """Empty input -> embed not called, returns 0."""
    service, provider, repo = _make_service()

    result = await service.generate_for_opportunities([])

    assert result == 0
    provider.embed.assert_not_awaited()
