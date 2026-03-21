# Stage 2 Embedding Clustering — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the broken LLM-batch clustering in Stage 2 with embedding-based HAC clustering + LLM naming + LLM review, producing semantically accurate opportunity clusters.

**Architecture:** Posts are embedded via DashScope text-embedding-v4 (1024-dim), clustered with scipy HAC (cosine, average-linkage, threshold=0.55), then LLM names multi-post clusters and reviews all cluster summaries to merge "different tool, same pain" cases. The `OpportunityCluster` dataclass and pipeline interface remain unchanged.

**Tech Stack:** DashScope embedding API (OpenAI-compatible), numpy, scipy (HAC), existing LLMProvider for naming/review.

---

### Task 1: Add numpy and scipy dependencies

**Files:**
- Modify: `backend/pyproject.toml:5-21`

**Step 1: Add dependencies**

Add `numpy` and `scipy` to the `dependencies` list in `pyproject.toml`:

```toml
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.34.0",
    "sqlalchemy[asyncio]>=2.0.0",
    "asyncpg>=0.30.0",
    "alembic>=1.14.0",
    "praw>=7.8.0",
    "openai>=1.0.0",
    "apscheduler>=3.10.0",
    "pydantic>=2.10.0",
    "pydantic-settings>=2.7.0",
    "httpx>=0.28.0",
    "feedparser>=6.0.0",
    "python-jose[cryptography]>=3.3.0",
    "bcrypt>=4.0.0",
    "langfuse>=2.0.0",
    "numpy>=1.26.0",
    "scipy>=1.12.0",
]
```

**Step 2: Install**

Run: `cd backend && pip install -e .`
Expected: Installs numpy and scipy successfully.

**Step 3: Commit**

```bash
git add backend/pyproject.toml
git commit -m "deps: add numpy and scipy for embedding-based clustering"
```

---

### Task 2: Add embedding config to Settings

**Files:**
- Modify: `backend/src/app/config.py:33-39`

**Step 1: Write the test**

Create `backend/tests/test_config.py`:

```python
from app.config import Settings


def test_embedding_defaults():
    s = Settings(
        jwt_secret_key="test-secret-not-default",
        database_url="postgresql+asyncpg://x",
    )
    assert s.embedding_model == "text-embedding-v4"
    assert s.embedding_dim == 1024
    assert s.embedding_batch_size == 10
    assert s.embedding_concurrency == 5
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_config.py::test_embedding_defaults -v`
Expected: FAIL — `Settings` has no attribute `embedding_model`.

**Step 3: Add config fields**

In `backend/src/app/config.py`, add these fields after the LLM section (after line 39):

```python
    # Embedding (DashScope, uses qwen_api_key)
    embedding_model: str = "text-embedding-v4"
    embedding_dim: int = 1024
    embedding_batch_size: int = 10
    embedding_concurrency: int = 5
```

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_config.py::test_embedding_defaults -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/config.py backend/tests/test_config.py
git commit -m "feat(config): add embedding model settings"
```

---

### Task 3: Create EmbeddingProvider

This module wraps the DashScope embedding API. It uses the OpenAI-compatible `/embeddings` endpoint at the same base_url as the LLM provider.

**Files:**
- Create: `backend/src/app/llm/embedding_provider.py`
- Create: `backend/tests/llm/test_embedding_provider.py`

**Step 1: Write the tests**

Create `backend/tests/llm/__init__.py` (empty file if it doesn't exist) and `backend/tests/llm/test_embedding_provider.py`:

```python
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
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/llm/test_embedding_provider.py -v`
Expected: FAIL — module `app.llm.embedding_provider` does not exist.

**Step 3: Implement EmbeddingProvider**

Create `backend/src/app/llm/embedding_provider.py`:

```python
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
                # Sort by index to preserve order
                sorted_data = sorted(response.data, key=lambda d: d.index)
                return [d.embedding for d in sorted_data]

        results = await asyncio.gather(*[_embed_batch(b) for b in batches])

        all_embeddings: list[list[float]] = []
        for batch_result in results:
            all_embeddings.extend(batch_result)

        return np.array(all_embeddings, dtype=np.float32)
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/llm/test_embedding_provider.py -v`
Expected: PASS (3 tests)

**Step 5: Commit**

```bash
git add backend/src/app/llm/embedding_provider.py backend/tests/llm/
git commit -m "feat(embedding): add EmbeddingProvider for DashScope text-embedding-v4"
```

---

### Task 4: Rewrite Stage 2 clustering

This is the core task. Replace the LLM-batch clustering with embedding + HAC + LLM naming + LLM review.

**Files:**
- Rewrite: `backend/src/app/analyzers/stage2_cluster.py`
- Rewrite: `backend/tests/analyzers/test_stage2.py`

**Step 1: Write the tests**

Rewrite `backend/tests/analyzers/test_stage2.py`. Key scenarios:
- Empty input → empty output
- Few posts (≤2) → 1:1 clusters without any calls
- Normal input → embeds, clusters by HAC, names clusters via LLM
- Embedding failure → falls back to 1:1 clusters
- LLM naming failure → uses fallback titles
- LLM review merges clusters with same pain but different tools

```python
import json
import pytest
import numpy as np
from unittest.mock import AsyncMock, MagicMock, patch
from app.analyzers.stage2_cluster import OpportunityClusterer, OpportunityCluster


def _make_posts(n: int) -> list[dict]:
    """Helper to generate n dummy posts."""
    return [
        {
            "source_id": str(i),
            "title": f"Post {i}",
            "content": f"Content for post {i}",
            "top_comments": [],
            "filter_keywords": [f"keyword{i}"],
            "source": "reddit",
            "community": "test",
            "pain_type": "pain_point",
        }
        for i in range(n)
    ]


def _make_embeddings(n: int, dim: int = 1024, groups: dict[int, list[int]] | None = None) -> np.ndarray:
    """Create embeddings where posts in the same group have high similarity.

    Args:
        n: Total number of posts
        dim: Embedding dimension
        groups: Mapping of group_id → list of post indices that should cluster together.
                Posts not in any group get unique random vectors.
    """
    rng = np.random.default_rng(42)
    embeddings = rng.standard_normal((n, dim)).astype(np.float32)

    if groups:
        for group_id, indices in groups.items():
            # Create a base vector for this group
            base = rng.standard_normal(dim).astype(np.float32)
            base = base / np.linalg.norm(base)
            for idx in indices:
                # Add small noise so they're similar but not identical
                noise = rng.standard_normal(dim).astype(np.float32) * 0.05
                embeddings[idx] = base + noise

    # L2-normalize all vectors
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    embeddings = embeddings / norms
    return embeddings


@pytest.mark.anyio
async def test_cluster_empty_input():
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()
    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)

    clusters = await clusterer.cluster([])
    assert clusters == []
    mock_embedding.embed.assert_not_called()


@pytest.mark.anyio
async def test_cluster_few_posts_no_embedding():
    """≤2 posts → each becomes its own cluster, no embedding or LLM calls."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()
    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)

    posts = _make_posts(2)
    clusters = await clusterer.cluster(posts)

    assert len(clusters) == 2
    assert clusters[0].posts == [posts[0]]
    assert clusters[1].posts == [posts[1]]
    mock_embedding.embed.assert_not_called()
    mock_llm.analyze.assert_not_called()


@pytest.mark.anyio
async def test_cluster_groups_similar_posts():
    """Posts with similar embeddings should be grouped together."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(5)
    # Posts 0,1,2 are similar; posts 3,4 are similar
    embeddings = _make_embeddings(5, groups={0: [0, 1, 2], 1: [3, 4]})
    mock_embedding.embed.return_value = embeddings

    # LLM naming response for 2 multi-post clusters
    mock_llm.analyze.side_effect = [
        # Stage 2c: naming
        json.dumps({"clusters": [
            {"index": 0, "title": "Cluster A", "summary": "Summary A"},
            {"index": 1, "title": "Cluster B", "summary": "Summary B"},
        ]}),
        # Stage 2d: review — no merges
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # Should produce 2 clusters
    multi_post_clusters = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi_post_clusters) == 2

    # Verify posts are correctly assigned
    cluster_sizes = sorted([len(c.posts) for c in clusters], reverse=True)
    assert cluster_sizes[0] == 3  # group 0
    assert cluster_sizes[1] == 2  # group 1


@pytest.mark.anyio
async def test_cluster_embedding_failure_fallback():
    """If embedding fails, fall back to 1:1 clusters."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()
    mock_embedding.embed.side_effect = Exception("API error")

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    posts = _make_posts(5)

    clusters = await clusterer.cluster(posts)

    assert len(clusters) == 5
    for i, c in enumerate(clusters):
        assert len(c.posts) == 1
        assert c.posts[0]["source_id"] == str(i)


@pytest.mark.anyio
async def test_cluster_llm_naming_failure():
    """If LLM naming fails, clusters should still be returned with fallback titles."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(5)
    embeddings = _make_embeddings(5, groups={0: [0, 1, 2]})
    mock_embedding.embed.return_value = embeddings

    # LLM naming fails
    mock_llm.analyze.side_effect = Exception("LLM error")

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # Should still return clusters with fallback titles
    multi = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi) >= 1
    # Fallback title should contain the first post's title
    assert posts[0]["title"] in multi[0].title or "Post" in multi[0].title


@pytest.mark.anyio
async def test_cluster_review_merges():
    """Stage 2d should merge clusters that the LLM identifies as same pain point."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(6)
    # Three separate groups that embedding thinks are different
    embeddings = _make_embeddings(6, groups={0: [0, 1], 1: [2, 3], 2: [4, 5]})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming — 3 clusters
        json.dumps({"clusters": [
            {"index": 0, "title": "Terraform dependency pain", "summary": "IaC deps"},
            {"index": 1, "title": "Ansible role dependency issues", "summary": "IaC deps"},
            {"index": 2, "title": "Unrelated cluster", "summary": "Other"},
        ]}),
        # Stage 2d: review — merge cluster 0 and 1
        json.dumps({
            "merge_groups": [[0, 1]],
            "titles": {"0": "IaC Dependency Management Pain"},
        }),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # 3 clusters → merge 2 → 2 final clusters
    assert len(clusters) == 2
    merged = [c for c in clusters if len(c.posts) == 4]
    assert len(merged) == 1
    assert merged[0].title == "IaC Dependency Management Pain"


@pytest.mark.anyio
async def test_cluster_output_has_correct_types():
    """Verify output matches OpportunityCluster dataclass."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(3)
    embeddings = _make_embeddings(3)
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        json.dumps({"clusters": []}),  # naming (no multi-post clusters possible with random embeddings)
        json.dumps({"merge_groups": []}),  # review
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    for c in clusters:
        assert isinstance(c, OpportunityCluster)
        assert isinstance(c.title, str)
        assert isinstance(c.summary, str)
        assert isinstance(c.post_indices, list)
        assert isinstance(c.posts, list)
        assert len(c.posts) > 0
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2.py -v`
Expected: FAIL — `OpportunityClusterer` constructor doesn't accept `embedding` parameter.

**Step 3: Implement the new Stage 2**

Rewrite `backend/src/app/analyzers/stage2_cluster.py`:

```python
import asyncio
import json
import logging
from dataclasses import dataclass, field

import numpy as np
from langfuse import observe
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

from app.llm.base import LLMProvider
from app.llm.embedding_provider import EmbeddingProvider
from app.llm.json_utils import extract_json

logger = logging.getLogger(__name__)

HAC_THRESHOLD = 0.55
HAC_LINKAGE_METHOD = "average"

# LLM naming: process clusters in batches to limit prompt size
NAMING_BATCH_SIZE = 30
NAMING_CONCURRENCY = 3


@dataclass
class OpportunityCluster:
    title: str
    summary: str
    post_indices: list[int]
    posts: list[dict] = field(default_factory=list)
    pain_type: str = ""


NAMING_SYSTEM_PROMPT = """You are a product opportunity analyst. Given groups of forum posts that have been algorithmically clustered by topic similarity, your job is to name each cluster with a clear, actionable product opportunity title and write a brief summary."""

NAMING_PROMPT = """Below are clusters of forum posts grouped by topic similarity. For each cluster, provide a product opportunity title and 2-3 sentence summary.

{clusters_text}

Respond ONLY with valid JSON (no markdown, no code blocks):
{{"clusters": [
  {{"index": 0, "title": "Clear product opportunity title", "summary": "2-3 sentence summary of the pain point and opportunity"}},
  ...
]}}

Rules:
- Include a result for EVERY cluster index shown above
- Title should describe a potential product, not just the problem
- Summary should explain the pain point and why it's an opportunity"""

REVIEW_SYSTEM_PROMPT = """You are a product opportunity analyst. You are reviewing a list of named opportunity clusters to find duplicates that describe the same underlying user pain point but were expressed with different tools or terminology."""

REVIEW_PROMPT = """Review these opportunity clusters. Merge any that describe the SAME underlying pain point, even if they mention different tools or technologies.

Clusters:
{clusters_text}

Rules:
- Only merge clusters that clearly describe the SAME underlying problem
- "Terraform dependency pain" and "Ansible role dependency issues" = same underlying pain (IaC dependency management), merge them
- "Slow CI" and "Bad API docs" = different problems, do NOT merge
- When merging, write an improved title that covers the merged clusters

Respond ONLY with valid JSON (no markdown, no code blocks):
{{
  "merge_groups": [[0, 3], [1, 5]],
  "titles": {{"0": "Improved title for merged group 0+3"}}
}}

merge_groups: list of lists. Each inner list contains cluster indices to merge.
titles: new title for the first index in each merge group.
Clusters not in any merge_group stay as-is.
If no merges needed, return {{"merge_groups": [], "titles": {{}}}}"""


class OpportunityClusterer:
    def __init__(self, llm: LLMProvider, embedding: EmbeddingProvider):
        self.llm = llm
        self.embedding = embedding

    def _build_embedding_text(self, post: dict) -> str:
        """Build text to embed, focused on the pain point rather than raw content."""
        parts = [post.get("title", "")]
        keywords = post.get("filter_keywords", [])
        if keywords:
            parts.append("Keywords: " + ", ".join(keywords))
        pain_type = post.get("pain_type", "")
        if pain_type:
            parts.append(f"Type: {pain_type}")
        content = post.get("content", "")
        if content:
            parts.append(content[:300])
        return "\n".join(parts)

    def _hac_cluster(self, embeddings: np.ndarray) -> list[list[int]]:
        """Run HAC on embeddings. Returns list of groups (each a list of indices)."""
        n = embeddings.shape[0]
        if n <= 1:
            return [[i] for i in range(n)]

        # Cosine similarity → distance
        # Normalize first (should already be, but be safe)
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1, norms)
        normed = embeddings / norms

        similarity = normed @ normed.T
        np.clip(similarity, -1.0, 1.0, out=similarity)
        distance = 1.0 - similarity

        # Zero out diagonal and ensure non-negative
        np.fill_diagonal(distance, 0.0)
        distance = np.maximum(distance, 0.0)

        # Condensed distance matrix for scipy
        condensed = squareform(distance, checks=False)

        Z = linkage(condensed, method=HAC_LINKAGE_METHOD)
        labels = fcluster(Z, t=1.0 - HAC_THRESHOLD, criterion="distance")

        # Group indices by label
        groups: dict[int, list[int]] = {}
        for idx, label in enumerate(labels):
            groups.setdefault(int(label), []).append(idx)

        return list(groups.values())

    async def _name_clusters(
        self, groups: list[list[int]], posts: list[dict]
    ) -> list[dict]:
        """Use LLM to name multi-post clusters. Returns list of {index, title, summary}.

        Single-post clusters get automatic names without LLM.
        """
        multi_groups = [(i, g) for i, g in enumerate(groups) if len(g) > 1]
        if not multi_groups:
            return []

        # Split into batches for LLM
        batches = [
            multi_groups[i : i + NAMING_BATCH_SIZE]
            for i in range(0, len(multi_groups), NAMING_BATCH_SIZE)
        ]
        semaphore = asyncio.Semaphore(NAMING_CONCURRENCY)

        async def _name_batch(batch: list[tuple[int, list[int]]]) -> list[dict]:
            async with semaphore:
                lines = []
                for cluster_idx, (orig_idx, group) in enumerate(batch):
                    post_lines = []
                    for post_idx in group[:10]:  # Limit posts per cluster for prompt size
                        p = posts[post_idx]
                        platform = p.get("source", "unknown")
                        post_lines.append(
                            f"  - [{platform}] {p.get('title', '')} | {p.get('content', '')[:150]}"
                        )
                    lines.append(
                        f"[Cluster {cluster_idx}] ({len(group)} posts):\n"
                        + "\n".join(post_lines)
                    )
                clusters_text = "\n\n".join(lines)
                prompt = NAMING_PROMPT.format(clusters_text=clusters_text)

                try:
                    response = await self.llm.analyze(
                        prompt=prompt,
                        model="fast",
                        system_prompt=NAMING_SYSTEM_PROMPT,
                    )
                    data = extract_json(response)
                    results = data.get("clusters", [])
                    # Map back to original indices
                    for r in results:
                        local_idx = r.get("index", 0)
                        if 0 <= local_idx < len(batch):
                            r["index"] = batch[local_idx][0]
                    return results
                except Exception as e:
                    logger.warning(f"LLM naming batch failed: {e}")
                    return []

        batch_results = await asyncio.gather(*[_name_batch(b) for b in batches])

        all_names: list[dict] = []
        for batch_result in batch_results:
            all_names.extend(batch_result)
        return all_names

    async def _review_and_merge(
        self, clusters: list[OpportunityCluster]
    ) -> list[OpportunityCluster]:
        """LLM reviews cluster names/summaries and merges 'different tool, same pain' clusters."""
        if len(clusters) <= 1:
            return clusters

        # Only review multi-post clusters + single-post clusters with enough detail
        lines = []
        for i, c in enumerate(clusters):
            lines.append(f"[{i}] Title: {c.title}\n    Summary: {c.summary}\n    Posts: {len(c.posts)}")
        clusters_text = "\n\n".join(lines)

        prompt = REVIEW_PROMPT.format(clusters_text=clusters_text)

        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=REVIEW_SYSTEM_PROMPT,
            )
            data = extract_json(response)
            merge_groups = data.get("merge_groups", [])
            titles = data.get("titles", {})

            if not merge_groups:
                return clusters

            merged_indices: set[int] = set()
            result: list[OpportunityCluster] = []

            for group in merge_groups:
                if len(group) < 2:
                    continue
                primary_idx = group[0]
                combined_posts: list[dict] = []
                combined_indices: list[int] = []

                for idx in group:
                    if 0 <= idx < len(clusters):
                        combined_posts.extend(clusters[idx].posts)
                        combined_indices.extend(clusters[idx].post_indices)
                        merged_indices.add(idx)

                new_title = titles.get(str(primary_idx), clusters[primary_idx].title)
                pain_types = [p.get("pain_type", "") for p in combined_posts if p.get("pain_type")]
                dominant_pain = max(set(pain_types), key=pain_types.count) if pain_types else ""

                result.append(OpportunityCluster(
                    title=new_title,
                    summary=clusters[primary_idx].summary,
                    post_indices=combined_indices,
                    posts=combined_posts,
                    pain_type=dominant_pain,
                ))

            # Add unmerged clusters
            for i, c in enumerate(clusters):
                if i not in merged_indices:
                    result.append(c)

            return result

        except Exception as e:
            logger.warning(f"LLM review/merge failed: {e}. Returning unmerged clusters.")
            return clusters

    @observe(name="stage2-cluster")
    async def cluster(self, posts: list[dict]) -> list[OpportunityCluster]:
        """Cluster filtered posts into opportunity groups using embedding + HAC.

        Flow: embed → HAC → LLM name → LLM review/merge.

        Args:
            posts: List of post dicts from Stage 1 (with filter_keywords added)
        Returns:
            List of OpportunityCluster with posts populated
        """
        if not posts:
            return []

        # Very few posts: each is its own cluster
        if len(posts) <= 2:
            return [
                OpportunityCluster(
                    title=post["title"],
                    summary=f"Pain point: {post['title']}",
                    post_indices=[i],
                    posts=[post],
                    pain_type=post.get("pain_type", ""),
                )
                for i, post in enumerate(posts)
            ]

        # Stage 2a: Embed all posts
        try:
            texts = [self._build_embedding_text(p) for p in posts]
            embeddings = await self.embedding.embed(texts)
            logger.info(f"Stage 2a: Embedded {len(posts)} posts ({embeddings.shape})")
        except Exception as e:
            logger.error(f"Stage 2a embedding failed: {e}. Falling back to 1:1 clusters.")
            return [
                OpportunityCluster(
                    title=post["title"],
                    summary=f"Pain point: {post['title']}",
                    post_indices=[i],
                    posts=[post],
                    pain_type=post.get("pain_type", ""),
                )
                for i, post in enumerate(posts)
            ]

        # Stage 2b: HAC clustering
        groups = self._hac_cluster(embeddings)
        multi_count = sum(1 for g in groups if len(g) > 1)
        single_count = sum(1 for g in groups if len(g) == 1)
        logger.info(
            f"Stage 2b: HAC produced {len(groups)} clusters "
            f"({multi_count} multi-post, {single_count} single-post)"
        )

        # Stage 2c: LLM naming for multi-post clusters
        name_results = await self._name_clusters(groups, posts)
        name_map: dict[int, dict] = {r["index"]: r for r in name_results if "index" in r}

        # Build OpportunityCluster objects
        clusters: list[OpportunityCluster] = []
        for i, group in enumerate(groups):
            group_posts = [posts[idx] for idx in group]
            pain_types = [p.get("pain_type", "") for p in group_posts if p.get("pain_type")]
            dominant_pain = max(set(pain_types), key=pain_types.count) if pain_types else ""

            if i in name_map:
                title = name_map[i].get("title", posts[group[0]]["title"])
                summary = name_map[i].get("summary", f"Pain point: {title}")
            elif len(group) == 1:
                title = posts[group[0]]["title"]
                summary = f"Pain point: {title}"
            else:
                # Fallback for multi-post clusters that weren't named
                title = posts[group[0]]["title"]
                summary = f"Cluster of {len(group)} related posts about: {title}"

            clusters.append(OpportunityCluster(
                title=title,
                summary=summary,
                post_indices=group,
                posts=group_posts,
                pain_type=dominant_pain,
            ))

        logger.info(f"Stage 2c: Named {len(clusters)} clusters ({len(name_map)} via LLM)")

        # Stage 2d: LLM review and merge
        clusters = await self._review_and_merge(clusters)
        logger.info(f"Stage 2d: Final cluster count after review: {len(clusters)}")

        return clusters
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2.py -v`
Expected: PASS (all tests)

**Step 5: Run the full test suite to check nothing broke**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All existing tests pass. Pay attention to any test that imports from `stage2_cluster` — the constructor signature changed (now requires `embedding`).

**Step 6: Commit**

```bash
git add backend/src/app/analyzers/stage2_cluster.py backend/tests/analyzers/test_stage2.py
git commit -m "feat(stage2): rewrite clustering with embedding HAC + LLM naming + review"
```

---

### Task 5: Wire EmbeddingProvider into pipeline factory

**Files:**
- Modify: `backend/src/app/services/pipeline_factory.py:27,176-188`

**Step 1: Write the test**

Add to `backend/tests/test_pipeline_factory.py` (create if needed):

```python
import pytest
from unittest.mock import patch, MagicMock

from app.services.pipeline_factory import create_pipeline


@pytest.mark.anyio
async def test_create_pipeline_injects_embedding():
    """Verify that create_pipeline passes an EmbeddingProvider to OpportunityClusterer."""
    with patch("app.services.pipeline_factory.async_session") as mock_session:
        mock_session.return_value = MagicMock()
        pipeline = await create_pipeline()

    # The clusterer should have an embedding attribute
    assert hasattr(pipeline.clusterer, "embedding")
    assert pipeline.clusterer.embedding is not None
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_pipeline_factory.py::test_create_pipeline_injects_embedding -v`
Expected: FAIL — `OpportunityClusterer` is still instantiated without `embedding`.

**Step 3: Update pipeline_factory.py**

In `backend/src/app/services/pipeline_factory.py`:

Add import at the top:
```python
from app.llm.embedding_provider import EmbeddingProvider
```

In the `create_pipeline()` function, after `llm = get_llm_provider()`, add:
```python
    embedding = EmbeddingProvider(
        api_key=settings.qwen_api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model=settings.embedding_model,
        dim=settings.embedding_dim,
        batch_size=settings.embedding_batch_size,
        concurrency=settings.embedding_concurrency,
    )
```

Update the `OpportunityClusterer` instantiation:
```python
        clusterer=OpportunityClusterer(llm=llm, embedding=embedding),
```

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_pipeline_factory.py::test_create_pipeline_injects_embedding -v`
Expected: PASS

**Step 5: Run full test suite**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests pass.

**Step 6: Commit**

```bash
git add backend/src/app/services/pipeline_factory.py backend/tests/test_pipeline_factory.py
git commit -m "feat(pipeline): wire EmbeddingProvider into pipeline factory"
```

---

### Task 6: Update max_deep_analyze to 30

**Files:**
- Modify: `backend/src/app/services/pipeline.py:449`

**Step 1: Update the value**

In `backend/src/app/services/pipeline.py`, line 449, change:
```python
            max_deep_analyze=25,
```
to:
```python
            max_deep_analyze=30,
```

**Step 2: Run full test suite**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests pass.

**Step 3: Commit**

```bash
git add backend/src/app/services/pipeline.py
git commit -m "feat(pipeline): increase max_deep_analyze from 25 to 30"
```

---

### Task 7: Integration smoke test

Run a manual end-to-end validation to make sure the new Stage 2 works with the real pipeline.

**Step 1: Verify imports work**

```bash
cd backend && python -c "
from app.analyzers.stage2_cluster import OpportunityClusterer, OpportunityCluster
from app.llm.embedding_provider import EmbeddingProvider
from app.services.pipeline_factory import create_pipeline
print('All imports OK')
"
```
Expected: "All imports OK"

**Step 2: Run the full test suite one final time**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests pass with no warnings about missing imports or wrong constructor signatures.

**Step 3: Final commit (if any fixes were needed)**

```bash
git add -A
git commit -m "fix: integration fixes for stage2 embedding clustering"
```
