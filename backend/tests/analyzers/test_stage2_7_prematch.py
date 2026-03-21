import json

import pytest
from unittest.mock import AsyncMock

from app.analyzers.stage2_cluster import OpportunityCluster
from app.analyzers.stage2_7_prematch import ProfilePreMatcher, PreMatchResult


def _make_cluster(title="Test Cluster"):
    return OpportunityCluster(
        title=title,
        summary="Users frustrated with X",
        post_indices=[0],
        posts=[{"source_id": "t3_abc", "title": title, "content": "..."}],
    )


SAMPLE_PROFILE = "[F1] Python expert | [F2] Interested in DevTools | [F3] Built SaaS products"


def _make_llm_response(matches: dict) -> str:
    return json.dumps({"matches": matches})


@pytest.mark.anyio
async def test_prematch_returns_one_result_per_cluster():
    """prematch returns one PreMatchResult per cluster with correct fields."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = _make_llm_response({
        "1": {
            "relevance_type": "core_match",
            "match_score": 7.5,
            "matched_fact_ids": ["F1", "F2"],
            "connection": "Directly related to Python DevTools",
            "analysis_angle": "Analyze from a Python tooling expert perspective",
        },
        "2": {
            "relevance_type": "adjacent",
            "match_score": 4.5,
            "matched_fact_ids": ["F3"],
            "connection": "SaaS pricing is relevant to SaaS builders",
            "analysis_angle": "Analyze from a SaaS founder perspective",
        },
    })

    matcher = ProfilePreMatcher(llm=mock_llm)
    clusters = [_make_cluster("Python Linter Tool"), _make_cluster("SaaS Pricing Pain")]

    results = await matcher.prematch(clusters, SAMPLE_PROFILE)

    assert len(results) == 2
    assert all(isinstance(r, PreMatchResult) for r in results)

    assert results[0].relevance_type == "core_match"
    assert results[0].match_score == 7.5
    assert results[0].matched_fact_ids == ["F1", "F2"]
    assert results[0].connection == "Directly related to Python DevTools"
    assert results[0].analysis_angle == "Analyze from a Python tooling expert perspective"

    assert results[1].relevance_type == "adjacent"
    assert results[1].match_score == 4.5
    assert results[1].matched_fact_ids == ["F3"]


@pytest.mark.anyio
async def test_prematch_clamps_scores():
    """Scores above 8.5 are clamped to 8.5; scores below 2.0 are clamped to 2.0."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = _make_llm_response({
        "1": {
            "relevance_type": "core_match",
            "match_score": 10.0,
            "matched_fact_ids": [],
            "connection": "Very relevant",
            "analysis_angle": "Analyze deeply",
        },
        "2": {
            "relevance_type": "discovery",
            "match_score": 0.0,
            "matched_fact_ids": [],
            "connection": "Not relevant",
            "analysis_angle": "Explore broadly",
        },
    })

    matcher = ProfilePreMatcher(llm=mock_llm)
    clusters = [_make_cluster("High Score"), _make_cluster("Low Score")]

    results = await matcher.prematch(clusters, SAMPLE_PROFILE)

    assert results[0].match_score == 8.5
    assert results[1].match_score == 2.0


@pytest.mark.anyio
async def test_prematch_empty_profile_skips_llm():
    """Empty or too-short profile skips LLM and returns discovery defaults with score 5.0."""
    mock_llm = AsyncMock()
    matcher = ProfilePreMatcher(llm=mock_llm)
    clusters = [_make_cluster("A"), _make_cluster("B")]

    # Empty string
    results = await matcher.prematch(clusters, "")
    assert len(results) == 2
    assert all(r.relevance_type == "discovery" for r in results)
    assert all(r.match_score == 5.0 for r in results)
    assert all(r.matched_fact_ids == [] for r in results)
    mock_llm.analyze.assert_not_called()

    # Too short
    results = await matcher.prematch(clusters, "short")
    assert len(results) == 2
    mock_llm.analyze.assert_not_called()

    # None
    results = await matcher.prematch(clusters, None)
    assert len(results) == 2
    mock_llm.analyze.assert_not_called()


@pytest.mark.anyio
async def test_prematch_llm_failure_returns_defaults():
    """LLM exception results in graceful degradation to discovery defaults."""
    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = RuntimeError("LLM service unavailable")

    matcher = ProfilePreMatcher(llm=mock_llm)
    clusters = [_make_cluster("Cluster A"), _make_cluster("Cluster B")]

    results = await matcher.prematch(clusters, SAMPLE_PROFILE)

    assert len(results) == 2
    assert all(r.relevance_type == "discovery" for r in results)
    assert all(r.match_score == 5.0 for r in results)
    assert all(r.matched_fact_ids == [] for r in results)


@pytest.mark.anyio
async def test_prematch_chunking():
    """25 clusters should result in 2 LLM calls (chunk of 20 + chunk of 5)."""
    call_count = 0

    async def mock_analyze(**kwargs):
        nonlocal call_count
        call_count += 1
        # Parse the prompt to figure out how many clusters are in this chunk
        prompt = kwargs.get("prompt", "")
        # Count numbered lines like '1. "...' to determine chunk size
        cluster_lines = [l for l in prompt.split("\n") if l.strip() and l.strip()[0].isdigit() and '."' in l]
        n = len(cluster_lines)
        matches = {}
        for i in range(1, n + 1):
            matches[str(i)] = {
                "relevance_type": "adjacent",
                "match_score": 5.0,
                "matched_fact_ids": [],
                "connection": "Related",
                "analysis_angle": "General angle",
            }
        return json.dumps({"matches": matches})

    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = mock_analyze

    matcher = ProfilePreMatcher(llm=mock_llm)
    clusters = [_make_cluster(f"Cluster {i}") for i in range(25)]

    results = await matcher.prematch(clusters, SAMPLE_PROFILE)

    assert len(results) == 25
    assert call_count == 2  # 20 + 5


@pytest.mark.anyio
async def test_prematch_missing_cluster_in_response():
    """If LLM omits a cluster from its response, that cluster gets a default result."""
    mock_llm = AsyncMock()
    # Only return match for cluster 1, omit cluster 2 and 3
    mock_llm.analyze.return_value = _make_llm_response({
        "1": {
            "relevance_type": "core_match",
            "match_score": 7.0,
            "matched_fact_ids": ["F1"],
            "connection": "Directly relevant",
            "analysis_angle": "Python perspective",
        },
        # "2" is missing
        # "3" is missing
    })

    matcher = ProfilePreMatcher(llm=mock_llm)
    clusters = [_make_cluster("A"), _make_cluster("B"), _make_cluster("C")]

    results = await matcher.prematch(clusters, SAMPLE_PROFILE)

    assert len(results) == 3

    # Cluster 1: parsed from LLM response
    assert results[0].relevance_type == "core_match"
    assert results[0].match_score == 7.0

    # Clusters 2 and 3: defaults
    assert results[1].relevance_type == "discovery"
    assert results[1].match_score == 5.0
    assert results[2].relevance_type == "discovery"
    assert results[2].match_score == 5.0


@pytest.mark.anyio
async def test_prematch_empty_clusters():
    """Empty cluster list returns empty results without calling LLM."""
    mock_llm = AsyncMock()
    matcher = ProfilePreMatcher(llm=mock_llm)

    results = await matcher.prematch([], SAMPLE_PROFILE)

    assert results == []
    mock_llm.analyze.assert_not_called()


@pytest.mark.anyio
async def test_prematch_uses_fast_model():
    """Pre-matching should use the 'fast' LLM tier."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = _make_llm_response({
        "1": {
            "relevance_type": "discovery",
            "match_score": 3.0,
            "matched_fact_ids": [],
            "connection": "New area",
            "analysis_angle": "General perspective",
        },
    })

    matcher = ProfilePreMatcher(llm=mock_llm)
    clusters = [_make_cluster("Test")]

    await matcher.prematch(clusters, SAMPLE_PROFILE)

    call_kwargs = mock_llm.analyze.call_args[1]
    assert call_kwargs["model"] == "standard"
