import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.reddit_collector import RedditCollector


# ── Fixtures ────────────────────────────────────────────────────────────


def _make_post(
    name: str = "t3_abc123",
    title: str = "Looking for a better project management tool",
    selftext: str = "I'm frustrated with Jira. Any alternatives?",
    score: int = 25,
    num_comments: int = 10,
    author: str = "testuser",
    created_utc: float | None = None,
    stickied: bool = False,
    permalink: str = "/r/SaaS/comments/abc123/looking_for/",
    upvote_ratio: float = 0.95,
) -> dict:
    return {
        "name": name,
        "title": title,
        "selftext": selftext,
        "score": score,
        "num_comments": num_comments,
        "author": author,
        "created_utc": created_utc or time.time() - 3600,
        "stickied": stickied,
        "permalink": permalink,
        "upvote_ratio": upvote_ratio,
        "is_self": True,
    }


def _make_comment(
    author: str = "commenter",
    body: str = "Try Linear, it's so much better",
    score: int = 15,
) -> dict:
    return {
        "kind": "t1",
        "data": {
            "author": author,
            "body": body,
            "score": score,
        },
    }


def _listing_response(posts: list[dict]) -> dict:
    return {
        "kind": "Listing",
        "data": {
            "children": [{"kind": "t3", "data": p} for p in posts],
            "after": None,
        },
    }


def _comments_response(comments: list[dict]) -> list[dict]:
    """Build the 2-element response Reddit returns for comment endpoints."""
    return [
        {"kind": "Listing", "data": {"children": []}},
        {"kind": "Listing", "data": {"children": comments}},
    ]


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "alternative to", "looking for"],
        negative=["hiring", "job posting", "salary"],
    )


def _collector() -> RedditCollector:
    return RedditCollector(keyword_filter=_kf())


# ── Helper to build mock client ─────────────────────────────────────────


def _mock_client(hot_posts=None, new_posts=None, comments=None):
    """Build a mock httpx.AsyncClient that routes by URL path."""
    hot_posts = hot_posts or []
    new_posts = new_posts or []
    comments = comments or [_make_comment()]

    async def mock_get(url, **kwargs):
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        if "/hot.json" in url:
            resp.json.return_value = _listing_response(hot_posts)
        elif "/new.json" in url:
            resp.json.return_value = _listing_response(new_posts)
        elif "/comments/" in url:
            resp.json.return_value = _comments_response(comments)
        else:
            resp.json.return_value = {"data": {"children": []}}
        return resp

    client = AsyncMock()
    client.get = mock_get
    return client


def _patch_collector(client):
    """Context manager helper to patch httpx.AsyncClient and asyncio.sleep."""
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        with patch("app.collectors.reddit_collector.httpx.AsyncClient") as mock_cls:
            mock_cls.return_value.__aenter__ = AsyncMock(return_value=client)
            mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            with patch("app.collectors.reddit_collector.asyncio.sleep", new_callable=AsyncMock):
                yield mock_cls
    return _ctx()


# ── Tests ────────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_basic():
    """Basic: 2 hot posts, 1 overlapping new post → 2 deduped results with comments."""
    post1 = _make_post(name="t3_001", title="Need a selfhosted Notion alternative")
    post2 = _make_post(name="t3_002", title="Frustrated with Slack pricing")
    dup = _make_post(name="t3_001", title="Need a selfhosted Notion alternative")

    client = _mock_client(hot_posts=[post1, post2], new_posts=[dup])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS", "hot_limit": 100, "new_limit": 100})

    assert len(results) == 2
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "reddit"
    assert results[0].community == "SaaS"
    assert results[0].source_id == "t3_001"
    assert results[1].source_id == "t3_002"
    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["body"] == "Try Linear, it's so much better"


@pytest.mark.anyio
async def test_stickied_posts_skipped():
    """Stickied posts should be filtered out."""
    stickied = _make_post(name="t3_sticky", title="Subreddit rules", stickied=True)
    normal = _make_post(name="t3_normal", title="Looking for a CRM tool")

    client = _mock_client(hot_posts=[stickied, normal])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS"})

    assert len(results) == 1
    assert results[0].source_id == "t3_normal"


@pytest.mark.anyio
async def test_old_posts_filtered():
    """Posts older than max_age_hours should be filtered out."""
    old = _make_post(name="t3_old", created_utc=time.time() - 72 * 3600)
    recent = _make_post(name="t3_new", created_utc=time.time() - 12 * 3600)

    client = _mock_client(hot_posts=[old, recent])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS", "max_age_hours": 48})

    assert len(results) == 1
    assert results[0].source_id == "t3_new"


@pytest.mark.anyio
async def test_low_score_filtered():
    """Posts below min_score should be filtered out."""
    low = _make_post(name="t3_low", score=1)
    high = _make_post(name="t3_high", score=10)

    client = _mock_client(hot_posts=[low, high])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS", "min_score": 5})

    assert len(results) == 1
    assert results[0].source_id == "t3_high"


@pytest.mark.anyio
async def test_negative_keyword_filter():
    """Posts matching negative keywords should be filtered out."""
    job = _make_post(name="t3_job", title="We're hiring a SaaS engineer", selftext="salary 150k")
    good = _make_post(name="t3_good", title="Need a better invoicing tool")

    client = _mock_client(hot_posts=[job, good])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS"})

    assert len(results) == 1
    assert results[0].source_id == "t3_good"


@pytest.mark.anyio
async def test_deleted_and_automod_comments_skipped():
    """Deleted and AutoModerator comments should not appear."""
    comments = [
        _make_comment(author="[deleted]", body="removed"),
        _make_comment(author="AutoModerator", body="This post was auto-moderated"),
        _make_comment(author="realuser", body="Have you tried Notion?"),
    ]
    post = _make_post(name="t3_001")

    client = _mock_client(hot_posts=[post], comments=comments)
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS"})

    assert len(results) == 1
    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["author"] == "realuser"


@pytest.mark.anyio
async def test_metadata_extra_populated():
    """metadata_extra should contain upvote_ratio and is_self."""
    post = _make_post(name="t3_001", upvote_ratio=0.87)

    client = _mock_client(hot_posts=[post])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS"})

    assert results[0].metadata_extra["upvote_ratio"] == 0.87
    assert results[0].metadata_extra["is_self"] is True


@pytest.mark.anyio
async def test_http_error_returns_empty():
    """HTTP errors should be handled gracefully and return empty list."""
    import httpx as httpx_mod

    client = AsyncMock()
    client.get = AsyncMock(side_effect=httpx_mod.HTTPError("429 Too Many Requests"))
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS"})

    assert results == []


@pytest.mark.anyio
async def test_empty_subreddit_returns_empty():
    """Empty subreddit should return empty list."""
    client = _mock_client(hot_posts=[], new_posts=[])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "emptysub"})

    assert results == []


@pytest.mark.anyio
async def test_url_uses_permalink():
    """URL should be constructed from permalink field."""
    post = _make_post(name="t3_001", permalink="/r/SaaS/comments/abc123/my_post/")

    client = _mock_client(hot_posts=[post])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS"})

    assert results[0].url == "https://www.reddit.com/r/SaaS/comments/abc123/my_post/"


@pytest.mark.anyio
async def test_language_is_english():
    """All Reddit posts should be tagged as English."""
    post = _make_post(name="t3_001")

    client = _mock_client(hot_posts=[post])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({"identifier": "SaaS"})

    assert results[0].language == "en"
