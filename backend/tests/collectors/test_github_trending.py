import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.github_collector import GitHubCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf():
    return KeywordFilter(positive=[], negative=["hiring"])


def _make_repo(
    node_id="R_abc123",
    full_name="cool-dev/new-tool",
    description="A developer tool that replaces X",
    html_url="https://github.com/cool-dev/new-tool",
    created_at="2026-02-15T10:00:00Z",
    stargazers_count=250,
    forks_count=30,
    language="Python",
    topics=None,
    owner_login="cool-dev",
):
    return {
        "node_id": node_id,
        "full_name": full_name,
        "name": full_name.split("/")[-1],
        "description": description,
        "html_url": html_url,
        "created_at": created_at,
        "stargazers_count": stargazers_count,
        "forks_count": forks_count,
        "language": language,
        "topics": topics or ["developer-tools", "cli"],
        "owner": {"login": owner_login},
    }


def _mock_repo_search_resp(items, total_count=None):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "total_count": total_count or len(items),
        "incomplete_results": False,
        "items": items,
    }
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_trending_mode_basic():
    """Trending mode returns repos as CollectedPosts."""
    repo = _make_repo()
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_repo_search_resp([repo]))
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "created:>2026-02-01 stars:>100",
            "type": "trending",
            "hot_limit": 30,
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "github"
    assert post.source_id == "gh_R_abc123"
    assert post.metadata_extra["github_item_type"] == "trending_repo"
    assert post.metadata_extra["repo_stars"] == 250
    assert post.metadata_extra["topics"] == ["developer-tools", "cli"]
    assert post.metadata_extra["language"] == "Python"
    assert post.metadata_extra["forks"] == 30
    assert post.score == 250  # score = stars for trending repos


@pytest.mark.anyio
async def test_trending_mode_max_age_days():
    """max_age_days injects created:> into query."""
    repo = _make_repo()
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_repo_search_resp([repo]))
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "stars:>100",
            "type": "trending",
            "hot_limit": 30,
            "max_age_days": 30,
        })

    assert len(results) == 1
    # Verify that the query was modified to include created:>
    call_args = mock_client.get.call_args
    query_param = call_args.kwargs.get("params", {}).get("q", "")
    assert "created:>" in query_param


@pytest.mark.anyio
async def test_trending_mode_keyword_filter():
    """Trending repos with negative keywords are filtered out."""
    repo = _make_repo(description="We are hiring Python developers")
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_repo_search_resp([repo]))
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "stars:>100",
            "type": "trending",
            "hot_limit": 30,
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_trending_mode_error_returns_empty():
    """Trending search errors return empty list."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("timeout"))
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "stars:>100",
            "type": "trending",
            "hot_limit": 30,
        })

    assert results == []
