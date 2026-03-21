import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.discourse_collector import DiscourseCollector, _strip_html
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["rust", "async", "performance", "tool"],
        negative=["spam", "off-topic"],
    )


def _make_listing_response(
    topics: list[dict], users: list[dict] | None = None
) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "topic_list": {"topics": topics},
        "users": users or [],
    }
    resp.raise_for_status = MagicMock()
    return resp


def _make_detail_response(posts: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "post_stream": {"posts": posts},
    }
    resp.raise_for_status = MagicMock()
    return resp


def _recent_iso() -> str:
    """Return an ISO timestamp within the last hour."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _old_iso(hours: int = 100) -> str:
    """Return an ISO timestamp N hours ago."""
    from datetime import datetime, timezone, timedelta
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


def _make_topic(
    topic_id: int = 1,
    title: str = "Async Rust performance tool",
    excerpt: str = "",
    slug: str = "async-rust-performance-tool",
    like_count: int = 10,
    posts_count: int = 5,
    views: int = 200,
    reply_count: int = 4,
    created_at: str | None = None,
    posters: list[dict] | None = None,
    category_id: int = 1,
    tags: list[str] | None = None,
    pinned: bool = False,
) -> dict:
    return {
        "id": topic_id,
        "title": title,
        "excerpt": excerpt,
        "slug": slug,
        "like_count": like_count,
        "posts_count": posts_count,
        "views": views,
        "reply_count": reply_count,
        "created_at": created_at or _recent_iso(),
        "posters": posters or [{"user_id": 100}],
        "category_id": category_id,
        "tags": tags or [],
        "pinned": pinned,
    }


def _make_post(
    post_number: int = 1,
    username: str = "testuser",
    cooked: str = "<p>Some content here</p>",
    score: float = 10.0,
    likes: int = 3,
    hidden: bool = False,
    user_deleted: bool = False,
) -> dict:
    actions_summary = [{"id": 2, "count": likes}] if likes else []
    return {
        "post_number": post_number,
        "username": username,
        "cooked": cooked,
        "score": score,
        "actions_summary": actions_summary,
        "hidden": hidden,
        "user_deleted": user_deleted,
    }


def _setup_mock(mock_cls, listing_resp, detail_resps: list | None = None):
    """Wire up the httpx.AsyncClient mock with listing + optional detail responses."""
    mock_client = AsyncMock()

    if detail_resps:
        # First call = listing, subsequent calls = detail
        mock_client.get = AsyncMock(side_effect=[listing_resp] + detail_resps)
    else:
        mock_client.get = AsyncMock(return_value=listing_resp)

    mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
    mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)
    return mock_client


# ── Unit tests ──────────────────────────────────────────────────────────


def test_strip_html():
    assert _strip_html("<p>Hello <b>world</b></p>") == "Hello world"
    assert _strip_html("") == ""
    assert _strip_html(None) == ""


@pytest.mark.anyio
async def test_collect_basic_with_enrichment():
    """Topics with enough replies should get detail enrichment."""
    collector = DiscourseCollector(keyword_filter=_kf())

    topics = [_make_topic(reply_count=5)]
    users = [{"id": 100, "username": "rustdev"}]

    detail_posts = [
        _make_post(post_number=1, cooked="<p>Full body about async Rust tool</p>", score=0),
        _make_post(post_number=2, username="helper", cooked="<p>Try using tokio runtime</p>", score=20, likes=5),
        _make_post(post_number=3, username="expert", cooked="<p>Performance tip here</p>", score=15, likes=3),
    ]

    with patch("app.collectors.discourse_collector.httpx.AsyncClient") as mock_cls:
        _setup_mock(
            mock_cls,
            _make_listing_response(topics, users),
            [_make_detail_response(detail_posts)],
        )

        results = await collector.collect({
            "identifier": "latest",
            "hot_limit": 10,
            "instance_url": "https://users.rust-lang.org",
        })

    assert len(results) == 1
    post = results[0]
    assert isinstance(post, CollectedPost)
    assert post.source == "discourse"
    assert post.content == "Full body about async Rust tool"
    assert len(post.top_comments) == 2
    assert post.top_comments[0]["author"] == "helper"
    assert post.top_comments[0]["score"] == 5


@pytest.mark.anyio
async def test_source_id_includes_domain():
    """source_id should include instance domain to avoid cross-instance collision."""
    collector = DiscourseCollector()

    topics = [_make_topic(topic_id=42, reply_count=0)]
    users = [{"id": 100, "username": "dev"}]

    with patch("app.collectors.discourse_collector.httpx.AsyncClient") as mock_cls:
        _setup_mock(mock_cls, _make_listing_response(topics, users))

        results = await collector.collect({
            "identifier": "latest",
            "instance_url": "https://users.rust-lang.org",
        })

    assert results[0].source_id == "discourse_users.rust-lang.org_42"


@pytest.mark.anyio
async def test_pinned_topics_filtered():
    """Pinned topics should be excluded."""
    collector = DiscourseCollector()

    topics = [
        _make_topic(topic_id=1, title="Welcome Post", pinned=True),
        _make_topic(topic_id=2, title="Real Discussion", reply_count=0),
    ]

    with patch("app.collectors.discourse_collector.httpx.AsyncClient") as mock_cls:
        _setup_mock(mock_cls, _make_listing_response(topics))

        results = await collector.collect({
            "identifier": "latest",
            "instance_url": "https://example.com",
        })

    assert len(results) == 1
    assert results[0].title == "Real Discussion"


@pytest.mark.anyio
async def test_old_topics_filtered():
    """Topics older than max_age_hours should be excluded."""
    collector = DiscourseCollector()

    topics = [
        _make_topic(topic_id=1, title="Recent", created_at=_recent_iso(), reply_count=0),
        _make_topic(topic_id=2, title="Old", created_at=_old_iso(200), reply_count=0),
    ]

    with patch("app.collectors.discourse_collector.httpx.AsyncClient") as mock_cls:
        _setup_mock(mock_cls, _make_listing_response(topics))

        results = await collector.collect({
            "identifier": "latest",
            "instance_url": "https://example.com",
            "max_age_hours": 72,
        })

    assert len(results) == 1
    assert results[0].title == "Recent"


@pytest.mark.anyio
async def test_low_engagement_skips_detail():
    """Topics with reply_count < min_replies should NOT trigger detail fetch."""
    collector = DiscourseCollector()

    topics = [_make_topic(topic_id=1, reply_count=0)]

    with patch("app.collectors.discourse_collector.httpx.AsyncClient") as mock_cls:
        mock_client = _setup_mock(mock_cls, _make_listing_response(topics))

        results = await collector.collect({
            "identifier": "latest",
            "instance_url": "https://example.com",
            "min_replies": 2,
        })

    # Should have been called once (listing only), not twice (listing + detail)
    assert mock_client.get.call_count == 1
    assert len(results) == 1
    # Content should fall back to title since no enrichment and no excerpt
    assert results[0].content == "Async Rust performance tool"
    assert results[0].top_comments == []


@pytest.mark.anyio
async def test_negative_keyword_filter():
    """Topics matching negative keywords should be excluded."""
    collector = DiscourseCollector(keyword_filter=_kf())

    topics = [_make_topic(title="Off-topic spam discussion", reply_count=0)]

    with patch("app.collectors.discourse_collector.httpx.AsyncClient") as mock_cls:
        _setup_mock(mock_cls, _make_listing_response(topics))

        results = await collector.collect({
            "identifier": "latest",
            "instance_url": "https://example.com",
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_hidden_and_deleted_comments_excluded():
    """Hidden or user-deleted replies should not appear in top_comments."""
    collector = DiscourseCollector()

    topics = [_make_topic(reply_count=5)]
    detail_posts = [
        _make_post(post_number=1, cooked="<p>OP body</p>"),
        _make_post(post_number=2, username="visible", cooked="<p>Good reply</p>", score=10),
        _make_post(post_number=3, username="hidden", cooked="<p>Hidden</p>", score=20, hidden=True),
        _make_post(post_number=4, username="deleted", cooked="<p>Deleted</p>", score=15, user_deleted=True),
    ]

    with patch("app.collectors.discourse_collector.httpx.AsyncClient") as mock_cls:
        _setup_mock(
            mock_cls,
            _make_listing_response(topics),
            [_make_detail_response(detail_posts)],
        )

        results = await collector.collect({
            "identifier": "latest",
            "instance_url": "https://example.com",
        })

    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["author"] == "visible"


@pytest.mark.anyio
async def test_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = DiscourseCollector()
    results = await collector.collect({
        "identifier": "unknown",
        "instance_url": "https://example.com",
    })
    assert results == []


@pytest.mark.anyio
async def test_missing_instance_url():
    """Missing instance_url should return empty list."""
    collector = DiscourseCollector()
    results = await collector.collect({"identifier": "latest"})
    assert results == []


@pytest.mark.anyio
async def test_metadata_enriched_flag():
    """metadata_extra should have enriched=True for topics that got detail fetch."""
    collector = DiscourseCollector()

    topics = [
        _make_topic(topic_id=1, reply_count=5),  # will be enriched
        _make_topic(topic_id=2, reply_count=0),  # won't be enriched
    ]
    detail_posts = [
        _make_post(post_number=1, cooked="<p>Full body</p>"),
    ]

    with patch("app.collectors.discourse_collector.httpx.AsyncClient") as mock_cls:
        _setup_mock(
            mock_cls,
            _make_listing_response(topics),
            [_make_detail_response(detail_posts)],
        )

        results = await collector.collect({
            "identifier": "latest",
            "instance_url": "https://example.com",
        })

    assert results[0].metadata_extra["enriched"] is True
    assert results[1].metadata_extra["enriched"] is False
