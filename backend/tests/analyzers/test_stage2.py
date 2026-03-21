import json
import pytest
import numpy as np
from unittest.mock import AsyncMock, MagicMock
from app.analyzers.stage2_cluster import OpportunityClusterer, OpportunityCluster


def _make_posts(n: int) -> list[dict]:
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
            "score": 10 * (i + 1),
            "num_comments": 5 * (i + 1),
            "opportunity_score": min(i + 2, 5),
        }
        for i in range(n)
    ]


def _make_embeddings(n: int, dim: int = 1024, groups: dict[int, list[int]] | None = None) -> np.ndarray:
    """Create embeddings where posts in the same group have high cosine similarity."""
    rng = np.random.default_rng(42)
    embeddings = rng.standard_normal((n, dim)).astype(np.float32)

    if groups:
        for group_id, indices in groups.items():
            base = rng.standard_normal(dim).astype(np.float32)
            base = base / np.linalg.norm(base)
            for idx in indices:
                noise = rng.standard_normal(dim).astype(np.float32) * 0.01
                embeddings[idx] = base + noise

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
    """2 or fewer posts -> each becomes its own cluster, no embedding or LLM calls."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()
    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)

    posts = _make_posts(2)
    clusters = await clusterer.cluster(posts)

    assert len(clusters) == 2
    all_posts = {c.posts[0]["source_id"] for c in clusters}
    assert all_posts == {"0", "1"}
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
        # Stage 2d: review - no merges
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    multi_post_clusters = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi_post_clusters) == 2

    cluster_sizes = sorted([len(c.posts) for c in clusters], reverse=True)
    assert cluster_sizes[0] == 3
    assert cluster_sizes[1] == 2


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
    all_source_ids = {c.posts[0]["source_id"] for c in clusters}
    assert all_source_ids == {"0", "1", "2", "3", "4"}
    for c in clusters:
        assert len(c.posts) == 1


@pytest.mark.anyio
async def test_cluster_llm_naming_failure():
    """If LLM naming fails, clusters should still be returned with fallback titles."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(5)
    embeddings = _make_embeddings(5, groups={0: [0, 1, 2]})
    mock_embedding.embed.return_value = embeddings

    # LLM naming fails, review also fails
    mock_llm.analyze.side_effect = Exception("LLM error")

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # Should still return clusters with fallback titles
    multi = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi) >= 1


@pytest.mark.anyio
async def test_cluster_review_merges():
    """Stage 2d should merge clusters that LLM identifies as same pain point."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(6)
    # Three separate groups
    embeddings = _make_embeddings(6, groups={0: [0, 1], 1: [2, 3], 2: [4, 5]})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming - 3 clusters
        json.dumps({"clusters": [
            {"index": 0, "title": "Terraform dependency pain", "summary": "IaC deps"},
            {"index": 1, "title": "Ansible role dependency issues", "summary": "IaC deps"},
            {"index": 2, "title": "Unrelated cluster", "summary": "Other"},
        ]}),
        # Stage 2d: review - merge cluster 0 and 1
        json.dumps({
            "merge_groups": [[0, 1]],
            "titles": {"0": "IaC Dependency Management Pain"},
        }),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # 3 -> merge 2 -> 2 final clusters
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
    embeddings = _make_embeddings(3)  # random, unlikely to cluster
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        json.dumps({"clusters": []}),  # naming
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


@pytest.mark.anyio
async def test_cluster_has_signal_score():
    """Every cluster should have a signal_score computed from its posts."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(3)
    embeddings = _make_embeddings(3)
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        json.dumps({"clusters": []}),
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    for c in clusters:
        assert hasattr(c, "signal_score")
        assert c.signal_score > 0


@pytest.mark.anyio
async def test_clusters_sorted_by_signal_score_descending():
    """Clusters should be returned sorted by signal_score, highest first."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(6)
    # Group 0: posts 0,1 (low opportunity_score: 2,3 avg=2.5)
    # Group 1: posts 2,3,4 (high opportunity_score: 4,5,5 avg=4.67)
    # Post 5: single (opportunity_score=5, but only 1 post)
    embeddings = _make_embeddings(6, groups={0: [0, 1], 1: [2, 3, 4]})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        json.dumps({"clusters": [
            {"index": 0, "title": "Low score cluster", "summary": "Low"},
            {"index": 1, "title": "High score cluster", "summary": "High"},
        ]}),
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    scores = [c.signal_score for c in clusters]
    assert scores == sorted(scores, reverse=True), \
        f"Clusters not sorted by signal_score: {scores}"

    # 3-post cluster should rank above 2-post cluster
    assert clusters[0].signal_score > clusters[1].signal_score


@pytest.mark.anyio
async def test_split_not_triggered_for_small_clusters():
    """Clusters with <=8 posts should not trigger the split step."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(6)
    embeddings = _make_embeddings(6, groups={0: [0, 1, 2], 1: [3, 4, 5]})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming
        json.dumps({"clusters": [
            {"index": 0, "title": "Cluster A", "summary": "Summary A"},
            {"index": 1, "title": "Cluster B", "summary": "Summary B"},
        ]}),
        # Stage 2d: review - no merges
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # Only 2 LLM calls (naming + review), no split call
    assert mock_llm.analyze.call_count == 2
    assert len(clusters) == 2


@pytest.mark.anyio
async def test_split_triggered_for_large_cluster():
    """Clusters with >8 posts should be split into sub-clusters by LLM."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(12)
    embeddings = _make_embeddings(12, groups={0: list(range(12))})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming - 1 big cluster
        json.dumps({"clusters": [
            {"index": 0, "title": "AI Agent Tools", "summary": "Mixed AI tools"},
        ]}),
        # Stage 2c.5: split - break into 2 sub-clusters
        json.dumps({"coherent": False, "sub_groups": [
            {"name": "OpenClaw Product Reviews", "posts": [0, 1, 2, 3, 4]},
            {"name": "AI Agent Platforms", "posts": [5, 6, 7, 8, 9, 10, 11]},
        ]}),
        # Stage 2d: review - no merges
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # 3 LLM calls (naming + split + review)
    assert mock_llm.analyze.call_count == 3
    # Original 1 cluster split into 2
    multi = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi) == 2
    titles = {c.title for c in multi}
    assert "OpenClaw Product Reviews" in titles
    assert "AI Agent Platforms" in titles


@pytest.mark.anyio
async def test_split_coherent_cluster_unchanged():
    """If LLM says cluster is coherent, it should remain unchanged."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(10)
    embeddings = _make_embeddings(10, groups={0: list(range(10))})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming
        json.dumps({"clusters": [
            {"index": 0, "title": "Focused Cluster", "summary": "All about one thing"},
        ]}),
        # Stage 2c.5: split - coherent, no split
        json.dumps({"coherent": True}),
        # Stage 2d: review skipped (only 1 cluster, _review_and_merge returns early)
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # 2 LLM calls: naming + split (review skipped for single cluster)
    assert mock_llm.analyze.call_count == 2
    multi = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi) == 1
    assert multi[0].title == "Focused Cluster"
    assert len(multi[0].posts) == 10


@pytest.mark.anyio
async def test_split_llm_failure_keeps_original_cluster():
    """If split LLM call fails, original cluster should be preserved."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(10)
    embeddings = _make_embeddings(10, groups={0: list(range(10))})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming
        json.dumps({"clusters": [
            {"index": 0, "title": "Big Cluster", "summary": "Summary"},
        ]}),
        # Stage 2c.5: split fails
        Exception("LLM timeout"),
        # Stage 2d: review
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    multi = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi) == 1
    assert multi[0].title == "Big Cluster"
    assert len(multi[0].posts) == 10
