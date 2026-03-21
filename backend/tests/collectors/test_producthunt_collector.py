import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.producthunt_collector import ProductHuntCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "wish there was"],
        negative=["hiring", "job posting"],
    )


def _make_post_node(
    id="12345",
    name="DebugMaster",
    tagline="Debug your code 10x faster",
    description="Debugging is painful. We built DebugMaster to fix that.",
    slug="debugmaster",
    votes_count=150,
    comments_count=25,
    reviews_rating=4.2,
    created_at="2026-03-01T10:00:00Z",
    featured_at="2026-03-01T12:00:00Z",
    url="https://www.producthunt.com/posts/debugmaster",
    topics=None,
    comments=None,
):
    return {
        "id": id,
        "name": name,
        "tagline": tagline,
        "description": description,
        "slug": slug,
        "website": "https://debugmaster.io",
        "votesCount": votes_count,
        "commentsCount": comments_count,
        "reviewsRating": reviews_rating,
        "createdAt": created_at,
        "featuredAt": featured_at,
        "url": url,
        "topics": topics or {
            "edges": [
                {"node": {"name": "Developer Tools", "slug": "developer-tools"}},
            ]
        },
        "comments": comments or {
            "edges": [
                {"node": {"body": "Does it support Python?", "votesCount": 8}},
                {"node": {"body": "Great product!", "votesCount": 3}},
            ]
        },
    }


def _mock_graphql_resp(nodes, has_next=False):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "data": {
            "posts": {
                "pageInfo": {"hasNextPage": has_next, "endCursor": "cursor123"},
                "edges": [{"node": n} for n in nodes],
            }
        }
    }
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_collect_today():
    """Collect today's products."""
    node = _make_post_node()
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_mock_graphql_resp([node]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "today", "hot_limit": 40, "min_votes": 10
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "producthunt"
    assert post.source_id == "ph_12345"
    assert post.title == "DebugMaster — Debug your code 10x faster"
    assert post.score == 150
    assert post.community == "developer-tools"
    assert post.language == "en"
    assert "[Product Launch]" in post.content
    assert "Debugging is painful" in post.content
    assert "rating 4.2/5" in post.content
    assert "150 upvotes" in post.content
    assert "Website: https://debugmaster.io" in post.content


@pytest.mark.anyio
async def test_min_votes_filter():
    """Products below min_votes are excluded."""
    low = _make_post_node(id="1", votes_count=5, name="LowVote")
    high = _make_post_node(id="2", votes_count=50, name="HighVote")
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_mock_graphql_resp([low, high]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "today", "hot_limit": 40, "min_votes": 20
        })

    assert len(results) == 1
    assert results[0].source_id == "ph_2"


@pytest.mark.anyio
async def test_empty_comments_excluded():
    """Empty-body comments are filtered out."""
    node = _make_post_node(comments={
        "edges": [
            {"node": {"body": "Great!", "votesCount": 5}},
            {"node": {"body": "", "votesCount": 0}},
        ]
    })
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_mock_graphql_resp([node]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "today", "hot_limit": 40, "min_votes": 10
        })

    assert len(results) == 1
    assert len(results[0].top_comments) == 1  # spam excluded


@pytest.mark.anyio
async def test_topic_collection_has_time_window():
    """Topic-based identifier passes both topic and postedAfter to GraphQL."""
    node = _make_post_node()
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_post(url, **kwargs):
            body = kwargs.get("json", {})
            variables = body.get("variables", {})
            assert variables.get("topic") == "developer-tools"
            assert variables.get("postedAfter") is not None, "topic mode must include postedAfter"
            return _mock_graphql_resp([node])

        mock_client.post = mock_post
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "developer-tools", "hot_limit": 30, "min_votes": 10
        })

    assert len(results) == 1


@pytest.mark.anyio
async def test_html_stripped_from_comments():
    """HTML tags are removed from comment bodies."""
    node = _make_post_node(comments={
        "edges": [
            {"node": {"body": "<p>Hey PH!<br><br>This is <strong>great</strong>.</p>", "votesCount": 5}},
            {"node": {"body": "<p></p>", "votesCount": 0}},  # empty after strip
        ]
    })
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=_mock_graphql_resp([node]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "today", "hot_limit": 40, "min_votes": 10
        })

    assert len(results) == 1
    assert len(results[0].top_comments) == 1
    comment = results[0].top_comments[0]["body"]
    assert "<p>" not in comment
    assert "<br>" not in comment
    assert "Hey PH!" in comment
    assert "great" in comment


@pytest.mark.anyio
async def test_http_error_returns_empty():
    collector = ProductHuntCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.producthunt_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=Exception("API error"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "today", "hot_limit": 40, "min_votes": 10
        })

    assert results == []
