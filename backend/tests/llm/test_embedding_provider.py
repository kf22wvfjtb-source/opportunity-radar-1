import numpy as np
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.llm.embedding_provider import EmbeddingProvider


def _mock_embedding_response(texts: list[str], dim: int = 1024):
    """Build a mock OpenAI embeddings response."""
    data = []
    for i, text in enumerate(texts):
        vec = np.random.default_rng(seed=i).standard_normal(dim).tolist()
        data.append(MagicMock(embedding=vec, index=i))
    response = MagicMock()
    response.data = data
    return response


@pytest.mark.anyio
async def test_embed_single_batch():
    """Texts within batch_size should result in a single API call."""
    provider = EmbeddingProvider(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="text-embedding-v4",
        dim=1024,
        batch_size=10,
        concurrency=5,
    )
    texts = ["hello world", "foo bar"]
    mock_resp = _mock_embedding_response(texts, dim=1024)

    with patch.object(provider._client.embeddings, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_resp
        result = await provider.embed(texts)

    assert isinstance(result, np.ndarray)
    assert result.shape == (2, 1024)
    mock_create.assert_called_once()
    call_kwargs = mock_create.call_args[1]
    assert call_kwargs["model"] == "text-embedding-v4"
    assert call_kwargs["dimensions"] == 1024


@pytest.mark.anyio
async def test_embed_multiple_batches():
    """15 texts with batch_size=10 should result in 2 API calls."""
    provider = EmbeddingProvider(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="text-embedding-v4",
        dim=1024,
        batch_size=10,
        concurrency=5,
    )
    texts = [f"text {i}" for i in range(15)]

    with patch.object(provider._client.embeddings, "create", new_callable=AsyncMock) as mock_create:
        mock_create.side_effect = [
            _mock_embedding_response(texts[:10], dim=1024),
            _mock_embedding_response(texts[10:], dim=1024),
        ]
        result = await provider.embed(texts)

    assert result.shape == (15, 1024)
    assert mock_create.call_count == 2


@pytest.mark.anyio
async def test_embed_empty():
    """Empty input returns empty array."""
    provider = EmbeddingProvider(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="text-embedding-v4",
        dim=1024,
    )
    result = await provider.embed([])
    assert isinstance(result, np.ndarray)
    assert result.shape == (0, 1024)
