import asyncio
import logging

import numpy as np
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


class EmbeddingProvider:
    """Wraps an OpenAI-compatible embeddings endpoint (e.g. DashScope)."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str = "text-embedding-v4",
        dim: int = 1024,
        batch_size: int = 10,
        concurrency: int = 5,
    ):
        self._client = AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=60.0)
        self._model = model
        self._dim = dim
        self._batch_size = batch_size
        self._semaphore = asyncio.Semaphore(concurrency)

    async def embed(self, texts: list[str]) -> np.ndarray:
        """Embed a list of texts. Returns (N, dim) numpy array."""
        if not texts:
            return np.empty((0, self._dim), dtype=np.float32)

        batches = [
            texts[i : i + self._batch_size]
            for i in range(0, len(texts), self._batch_size)
        ]

        async def _embed_batch(batch: list[str]) -> list[list[float]]:
            async with self._semaphore:
                response = await self._client.embeddings.create(
                    input=batch,
                    model=self._model,
                    dimensions=self._dim,
                )
                sorted_data = sorted(response.data, key=lambda d: d.index)
                return [d.embedding for d in sorted_data]

        results = await asyncio.gather(*[_embed_batch(b) for b in batches])

        all_embeddings: list[list[float]] = []
        for batch_result in results:
            all_embeddings.extend(batch_result)

        return np.array(all_embeddings, dtype=np.float32)
