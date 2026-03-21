from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.hashnode_collector import HashnodeCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["python", "automation", "tool"],
        negative=["hiring", "job posting"],
    )


def _make_gql_response(edges: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"data": {"feed": {"edges": edges}}}
    resp.raise_for_status = MagicMock()
    return resp


def _make_edge(
    node_id: str = "abc123",
    title: str = "A Python automation tool",
    brief: str = "Great tool for automating workflows",
    url: str = "https://hashnode.com/post/abc123",
    reaction_count: int = 50,
    reply_count: int = 5,
    username: str = "pydev",
    published_at: str = "2026-03-01T12:00:00Z",
    tags: list[str] | None = None,
) -> dict:
    return {
        "node": {
            "id": node_id,
            "title": title,
            "brief": brief,
            "url": url,
            "reactionCount": reaction_count,
            "replyCount": reply_count,
            "publishedAt": published_at,
            "author": {"username": username},
            "tags": [{"name": t} for t in (tags or ["Python"])],
        }
    }


@pytest.mark.anyio
async def test_collect_tag_basic():
    """Should parse Hashnode GraphQL response and return CollectedPosts."""
    collector = HashnodeCollector(keyword_filter=_kf())

    edges = [_make_edge()]

    with patch("app.collectors.hashnode_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_make_gql_response(edges))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "tag:python", "hot_limit": 10})

    assert len(results) == 1
    assert isinstance(results[0], CollectedPost)
    assert results[0].source == "hashnode"
    assert results[0].source_id == "hashnode_abc123"
    assert results[0].score == 50
    assert results[0].num_comments == 5


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for Hashnode articles."""
    collector = HashnodeCollector(keyword_filter=_kf())

    edges = [
        _make_edge(
            node_id="xyz",
            title="Python tool review",
            brief="Detailed review of automation tools",
            username="reviewer",
            tags=["Python", "Tools"],
        )
    ]

    with patch("app.collectors.hashnode_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_make_gql_response(edges))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "tag:python"})

    post = results[0]
    assert post.author == "reviewer"
    assert post.community == "hashnode/tag:python"
    assert post.metadata_extra["tags"] == ["Python", "Tools"]


@pytest.mark.anyio
async def test_collect_featured():
    """Should handle 'featured' identifier."""
    collector = HashnodeCollector(keyword_filter=_kf())

    edges = [_make_edge(title="Amazing Python automation")]

    with patch("app.collectors.hashnode_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_make_gql_response(edges))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "featured"})

    assert len(results) == 1
    assert results[0].community == "hashnode/featured"


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Articles matching negative keywords should be excluded."""
    collector = HashnodeCollector(keyword_filter=_kf())

    edges = [_make_edge(title="Job posting: hiring Python developer", brief="We are hiring")]

    with patch("app.collectors.hashnode_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_make_gql_response(edges))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "tag:python"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = HashnodeCollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "unknown:test"})
    assert results == []
