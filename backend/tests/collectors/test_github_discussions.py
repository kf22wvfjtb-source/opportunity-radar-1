import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.github_collector import GitHubCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf():
    return KeywordFilter(
        positive=["wish there was"],
        negative=["hiring"],
    )


def _make_discussion_graphql_response(discussions):
    """Build a GraphQL search response."""
    nodes = []
    for d in discussions:
        nodes.append({
            "id": d.get("id", "D_abc123"),
            "number": d.get("number", 1),
            "title": d.get("title", "Feature discussion"),
            "body": d.get("body", "I wish there was a better way"),
            "url": d.get("url", "https://github.com/owner/repo/discussions/1"),
            "createdAt": d.get("createdAt", "2026-02-01T10:00:00Z"),
            "upvoteCount": d.get("upvoteCount", 0),
            "author": {"login": d.get("author", "user1")},
            "isAnswered": d.get("isAnswered", False),
            "comments": {"totalCount": d.get("commentCount", 5)},
            "reactionGroups": [
                {"content": "THUMBS_UP", "reactors": {"totalCount": d.get("thumbsUp", 10)}},
                {"content": "HEART", "reactors": {"totalCount": d.get("heart", 0)}},
                {"content": "ROCKET", "reactors": {"totalCount": d.get("rocket", 0)}},
                {"content": "EYES", "reactors": {"totalCount": d.get("eyes", 3)}},
            ],
            "repository": {
                "nameWithOwner": d.get("repo", "owner/repo"),
                "stargazerCount": d.get("stars", 5000),
            },
            "category": {"name": d.get("category", "Ideas")},
        })
    return {
        "data": {
            "search": {
                "discussionCount": len(nodes),
                "nodes": nodes,
            }
        }
    }


@pytest.mark.anyio
async def test_discussion_mode_basic():
    """Discussion mode returns posts from GraphQL search."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = _make_discussion_graphql_response([
            {"title": "Wish there was a better CLI", "thumbsUp": 15},
        ])
        mock_resp.raise_for_status = MagicMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": '"wish there was" is:open type:discussion',
            "type": "discussion",
            "hot_limit": 40,
            "min_reactions": 0,
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "github"
    assert post.source_id.startswith("gh_")
    assert post.metadata_extra["github_item_type"] == "discussion"
    assert post.metadata_extra["is_answered"] is False
    assert post.metadata_extra["category"] == "Ideas"
    assert post.metadata_extra["repo_stars"] == 5000
    assert post.score > 0


@pytest.mark.anyio
async def test_discussion_mode_filters_by_keyword():
    """Discussion mode respects keyword filter."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = _make_discussion_graphql_response([
            {"title": "We are hiring engineers", "body": "hiring for senior role", "thumbsUp": 20},
        ])
        mock_resp.raise_for_status = MagicMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test query type:discussion",
            "type": "discussion",
            "hot_limit": 40,
            "min_reactions": 0,
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_discussion_min_reactions_filter():
    """Discussions below min_reactions (engagement) threshold are excluded."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        # engagement = upvoteCount(0) + thumbsUp(1) + heart(0) + rocket(0) = 1 < 5
        mock_resp.json.return_value = _make_discussion_graphql_response([
            {"title": "Wish there was X", "thumbsUp": 1, "upvoteCount": 0},
        ])
        mock_resp.raise_for_status = MagicMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test type:discussion",
            "type": "discussion",
            "hot_limit": 40,
            "min_reactions": 5,
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_discussion_min_repo_stars_filter():
    """Discussions from low-star repos are excluded when min_repo_stars is set."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = _make_discussion_graphql_response([
            {"id": "D_low_star", "title": "Wish there was X", "thumbsUp": 10, "stars": 50},   # below threshold
            {"id": "D_high_star", "title": "Wish there was Y", "thumbsUp": 10, "stars": 500},  # above threshold
        ])
        mock_resp.raise_for_status = MagicMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test type:discussion",
            "type": "discussion",
            "hot_limit": 40,
            "min_reactions": 0,
            "min_repo_stars": 100,
        })

    assert len(results) == 1
    assert results[0].metadata_extra["repo_stars"] == 500


@pytest.mark.anyio
async def test_discussion_score_uses_engagement_not_flat():
    """Discussion score should reflect upvotes + reactions, not a flat 20."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = _make_discussion_graphql_response([
            {"title": "Wish there was a better way", "thumbsUp": 5, "heart": 3, "rocket": 2, "upvoteCount": 10},
        ])
        mock_resp.raise_for_status = MagicMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test type:discussion",
            "type": "discussion",
            "hot_limit": 40,
            "min_reactions": 0,
        })

    assert len(results) == 1
    # engagement = 10 (upvotes) + 5 (thumbs_up) + 3 (heart) + 2 (rocket) = 20
    # score should be > 20 (engagement * age_mult, no abandoned_bonus)
    assert results[0].score != 20  # not the flat bug value
    assert results[0].score > 20   # engagement=20 * age_mult > 1.0


@pytest.mark.anyio
async def test_discussion_graphql_error_returns_empty():
    """GraphQL errors return empty list."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=Exception("GraphQL error"))
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test type:discussion",
            "type": "discussion",
            "hot_limit": 40,
        })

    assert results == []
