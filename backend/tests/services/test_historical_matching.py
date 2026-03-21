"""Tests for _match_historical_opportunities() in AnalysisPipeline."""

import json
import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from app.analyzers.stage2_cluster import OpportunityCluster
from app.services.pipeline import AnalysisPipeline


_TEST_USER_ID = uuid.uuid4()


def _make_pipeline(**overrides):
    """Create a pipeline with all mocked dependencies."""
    mock_collector = AsyncMock()
    defaults = {
        "collectors": {"reddit": mock_collector},
        "rough_filter": AsyncMock(),
        "clusterer": AsyncMock(),
        "deep_analyzer": AsyncMock(),
        "report_generator": AsyncMock(),
        "raw_post_repo": AsyncMock(),
        "opportunity_repo": AsyncMock(),
        "report_repo": AsyncMock(),
        "source_repo": AsyncMock(),
        "preference_repo": AsyncMock(),
    }
    defaults.update(overrides)
    return AnalysisPipeline(
        **{k: v for k, v in defaults.items() if not k.startswith("_")}
    ), defaults


def _make_cluster(title="Test Cluster", summary="Test summary"):
    return OpportunityCluster(
        title=title,
        summary=summary,
        post_indices=[0],
        posts=[{"source_id": "t3_abc", "title": "Test Post", "content": "body"}],
    )


def _make_historical(opp_id=None, title="Old Opportunity", occurrence_count=1):
    return {
        "id": str(opp_id or uuid.uuid4()),
        "title": title,
        "one_liner": "An old opportunity",
        "occurrence_count": occurrence_count,
        "last_seen_at": "2026-03-01T00:00:00+00:00",
        "first_seen_at": "2026-02-15T00:00:00+00:00",
    }


@pytest.mark.anyio
async def test_no_historical_returns_empty():
    """When there are no historical opportunities, return empty dict."""
    pipeline, mocks = _make_pipeline()
    mocks["opportunity_repo"].get_recent_titles.return_value = []

    clusters = [_make_cluster()]
    result = await pipeline._match_historical_opportunities(clusters, _TEST_USER_ID)

    assert result == {}
    mocks["opportunity_repo"].get_recent_titles.assert_called_once_with(
        _TEST_USER_ID, days=30
    )


@pytest.mark.anyio
async def test_matches_returned_correctly():
    """When LLM returns a match, the correct mapping is returned."""
    hist_id = str(uuid.uuid4())
    historical = [_make_historical(opp_id=hist_id, title="Deploy Tool Woes")]

    pipeline, mocks = _make_pipeline()
    mocks["opportunity_repo"].get_recent_titles.return_value = historical

    # Mock the LLM analyze call on deep_analyzer.llm
    mocks["deep_analyzer"].llm = AsyncMock()
    mocks["deep_analyzer"].llm.analyze.return_value = json.dumps({
        "matches": {"1": hist_id}
    })

    clusters = [_make_cluster(title="Deploy Tool Frustrations")]
    result = await pipeline._match_historical_opportunities(clusters, _TEST_USER_ID)

    assert 0 in result
    assert result[0]["id"] == hist_id
    assert result[0]["title"] == "Deploy Tool Woes"


@pytest.mark.anyio
async def test_no_match_returns_null():
    """When LLM returns null for a cluster, it should not appear in matches."""
    historical = [_make_historical(title="Unrelated Opportunity")]

    pipeline, mocks = _make_pipeline()
    mocks["opportunity_repo"].get_recent_titles.return_value = historical

    mocks["deep_analyzer"].llm = AsyncMock()
    mocks["deep_analyzer"].llm.analyze.return_value = json.dumps({
        "matches": {"1": None}
    })

    clusters = [_make_cluster(title="Brand New Topic")]
    result = await pipeline._match_historical_opportunities(clusters, _TEST_USER_ID)

    assert result == {}


@pytest.mark.anyio
async def test_malformed_json_returns_empty():
    """When LLM returns garbage, gracefully return empty dict."""
    historical = [_make_historical()]

    pipeline, mocks = _make_pipeline()
    mocks["opportunity_repo"].get_recent_titles.return_value = historical

    mocks["deep_analyzer"].llm = AsyncMock()
    mocks["deep_analyzer"].llm.analyze.return_value = "this is not valid json at all!!"

    clusters = [_make_cluster()]
    result = await pipeline._match_historical_opportunities(clusters, _TEST_USER_ID)

    assert result == {}


@pytest.mark.anyio
async def test_multiple_clusters_some_match():
    """With 3 clusters, only 1 matches a historical opportunity."""
    hist_id = str(uuid.uuid4())
    historical = [_make_historical(opp_id=hist_id, title="Deploy Pain")]

    pipeline, mocks = _make_pipeline()
    mocks["opportunity_repo"].get_recent_titles.return_value = historical

    mocks["deep_analyzer"].llm = AsyncMock()
    mocks["deep_analyzer"].llm.analyze.return_value = json.dumps({
        "matches": {
            "1": None,
            "2": hist_id,
            "3": None,
        }
    })

    clusters = [
        _make_cluster(title="New Topic A"),
        _make_cluster(title="Deploy Frustrations"),
        _make_cluster(title="New Topic B"),
    ]
    result = await pipeline._match_historical_opportunities(clusters, _TEST_USER_ID)

    # Only cluster index 1 (prompt "2" maps to 0-based index 1) should match
    assert len(result) == 1
    assert 1 in result
    assert result[1]["id"] == hist_id


@pytest.mark.anyio
async def test_uses_fast_model():
    """Historical matching should use model='fast' for the LLM call."""
    historical = [_make_historical()]

    pipeline, mocks = _make_pipeline()
    mocks["opportunity_repo"].get_recent_titles.return_value = historical

    mocks["deep_analyzer"].llm = AsyncMock()
    mocks["deep_analyzer"].llm.analyze.return_value = json.dumps({
        "matches": {"1": None}
    })

    clusters = [_make_cluster()]
    await pipeline._match_historical_opportunities(clusters, _TEST_USER_ID)

    call_kwargs = mocks["deep_analyzer"].llm.analyze.call_args[1]
    assert call_kwargs["model"] == "fast"


@pytest.mark.anyio
async def test_llm_exception_returns_empty():
    """When the LLM call raises an exception, return empty dict gracefully."""
    historical = [_make_historical()]

    pipeline, mocks = _make_pipeline()
    mocks["opportunity_repo"].get_recent_titles.return_value = historical

    mocks["deep_analyzer"].llm = AsyncMock()
    mocks["deep_analyzer"].llm.analyze.side_effect = Exception("LLM timeout")

    clusters = [_make_cluster()]
    result = await pipeline._match_historical_opportunities(clusters, _TEST_USER_ID)

    assert result == {}


@pytest.mark.anyio
async def test_null_string_value_treated_as_no_match():
    """When LLM returns string 'null' instead of JSON null, treat as no match."""
    historical = [_make_historical()]

    pipeline, mocks = _make_pipeline()
    mocks["opportunity_repo"].get_recent_titles.return_value = historical

    mocks["deep_analyzer"].llm = AsyncMock()
    mocks["deep_analyzer"].llm.analyze.return_value = json.dumps({
        "matches": {"1": "null"}
    })

    clusters = [_make_cluster()]
    result = await pipeline._match_historical_opportunities(clusters, _TEST_USER_ID)

    assert result == {}
