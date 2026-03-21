import time
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.twitter_collector import TwitterCollector


# ── Fixtures ──────────────────────────────────────────────────────────


def _recent_timestamp() -> str:
    """Return a Twitter-format timestamp for 1 hour ago (always within 48h)."""
    dt = datetime.now(timezone.utc) - timedelta(hours=1)
    return dt.strftime("%a %b %d %H:%M:%S %z %Y")


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "alternative to", "looking for"],
        negative=["hiring", "job posting", "salary"],
    )


def _make_tweet(
    id: str = "1234567890",
    text: str = "Frustrated with Jira, looking for alternative project management",
    author_name: str = "testuser",
    author_screen_name: str = "testuser",
    favorite_count: int = 25,
    retweet_count: int = 5,
    reply_count: int = 10,
    quote_count: int = 2,
    view_count: str = "1500",
    created_at: str | None = None,
    lang: str = "en",
    hashtags: list | None = None,
    in_reply_to: dict | None = None,
) -> dict:
    if created_at is None:
        created_at = _recent_timestamp()
    return {
        "id": id,
        "text": text,
        "author": {
            "name": author_name,
            "userName": author_screen_name,
            "id": "user_001",
        },
        "likeCount": favorite_count,
        "retweetCount": retweet_count,
        "replyCount": reply_count,
        "quoteCount": quote_count,
        "viewCount": view_count,
        "createdAt": created_at,
        "lang": lang,
        "entities": {
            "hashtags": [{"text": h} for h in (hashtags or [])],
        },
        "inReplyToId": in_reply_to,
        "isReply": in_reply_to is not None,
    }


def _make_reply(
    id: str = "reply_001",
    text: str = "Try Linear, it's so much better!",
    author_name: str = "replier",
    author_screen_name: str = "replier",
    favorite_count: int = 8,
) -> dict:
    return {
        "id": id,
        "text": text,
        "author": {
            "name": author_name,
            "userName": author_screen_name,
            "id": "user_reply",
        },
        "likeCount": favorite_count,
        "retweetCount": 0,
        "replyCount": 0,
        "quoteCount": 0,
        "viewCount": "100",
        "createdAt": _recent_timestamp(),
        "lang": "en",
        "entities": {"hashtags": []},
        "inReplyToId": "1234567890",
        "isReply": True,
    }


def _search_response(tweets: list[dict], cursor: str | None = None) -> dict:
    return {
        "tweets": tweets,
        "has_next_page": cursor is not None,
        "next_cursor": cursor,
    }


def _replies_response(replies: list[dict]) -> dict:
    # Real API returns "tweets" key for replies (despite docs saying "replies")
    return {
        "tweets": replies,
        "has_next_page": False,
        "next_cursor": None,
    }


def _collector() -> TwitterCollector:
    return TwitterCollector(api_key="test-key", keyword_filter=_kf())


def _mock_client(search_responses=None, replies_responses=None):
    """Build a mock httpx.AsyncClient that routes by URL path."""
    search_iter = iter(search_responses or [_search_response([])])
    replies_resp = replies_responses or _replies_response([])

    async def mock_get(url, **kwargs):
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        if "advanced_search" in url:
            try:
                resp.json.return_value = next(search_iter)
            except StopIteration:
                resp.json.return_value = _search_response([])
        elif "replies" in url:
            resp.json.return_value = replies_resp
        else:
            resp.json.return_value = {"tweets": []}
        return resp

    client = AsyncMock()
    client.get = mock_get
    return client


def _patch_collector(client):
    from contextlib import contextmanager

    @contextmanager
    def _ctx():
        with patch("app.collectors.twitter_collector.httpx.AsyncClient") as mock_cls:
            mock_cls.return_value.__aenter__ = AsyncMock(return_value=client)
            mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)
            with patch("app.collectors.twitter_collector.asyncio.sleep", new_callable=AsyncMock):
                yield mock_cls
    return _ctx()


# ── Tests ─────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_basic():
    """Basic: search returns 2 tweets → 2 CollectedPost results."""
    tweet1 = _make_tweet(id="001", text="Frustrated with Jira pricing")
    tweet2 = _make_tweet(id="002", text="Looking for a CRM alternative")

    client = _mock_client(
        search_responses=[_search_response([tweet1, tweet2])],
    )
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": '("frustrated" OR "looking for") lang:en',
            "community": "pain_points",
        })

    assert len(results) == 2
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "twitter"
    assert results[0].source_id == "001"
    assert results[0].community == "pain_points"
    assert results[0].score == 30  # 25 likes + 5 retweets
    assert results[0].num_comments == 10
    assert results[0].author == "testuser"
    assert results[0].language == "en"
    assert "x.com" in results[0].url


@pytest.mark.anyio
async def test_title_truncated_from_content():
    """Title should be first 100 chars of tweet text."""
    long_text = "A" * 200
    tweet = _make_tweet(id="001", text=long_text)

    client = _mock_client(search_responses=[_search_response([tweet])])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
        })

    assert len(results[0].title) == 100
    assert results[0].content == long_text


@pytest.mark.anyio
async def test_negative_keyword_filtered():
    """Tweets matching negative keywords are excluded."""
    job = _make_tweet(id="001", text="We're hiring a SaaS engineer, salary 200k")
    good = _make_tweet(id="002", text="Frustrated with Slack notifications")

    client = _mock_client(search_responses=[_search_response([job, good])])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
        })

    assert len(results) == 1
    assert results[0].source_id == "002"


@pytest.mark.anyio
async def test_old_tweets_filtered():
    """Tweets older than max_age_hours are excluded."""
    old_dt = datetime.now(timezone.utc) - timedelta(hours=72)
    old_ts = old_dt.strftime("%a %b %d %H:%M:%S %z %Y")
    old = _make_tweet(id="001", created_at=old_ts)
    recent = _make_tweet(id="002")  # defaults to 1h ago

    client = _mock_client(search_responses=[_search_response([old, recent])])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
            "max_age_hours": 48,
        })

    assert len(results) == 1
    assert results[0].source_id == "002"


@pytest.mark.anyio
async def test_pagination():
    """Collector follows cursor for multiple pages."""
    page1_tweet = _make_tweet(id="001", text="Frustrated with slow CI")
    page2_tweet = _make_tweet(id="002", text="Looking for deploy tool")

    client = _mock_client(search_responses=[
        _search_response([page1_tweet], cursor="cursor_page2"),
        _search_response([page2_tweet]),
    ])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
            "max_pages": 2,
        })

    assert len(results) == 2


@pytest.mark.anyio
async def test_max_pages_respected():
    """Collector stops at max_pages even if more pages available."""
    tweet = _make_tweet(id="001", text="Frustrated with testing tools")

    client = _mock_client(search_responses=[
        _search_response([tweet], cursor="cursor_page2"),
        _search_response([_make_tweet(id="002", text="Looking for alt")], cursor="cursor_page3"),
        _search_response([_make_tweet(id="003", text="Pain point here")]),
    ])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
            "max_pages": 1,
        })

    assert len(results) == 1
    assert results[0].source_id == "001"


@pytest.mark.anyio
async def test_replies_fetched_for_high_score():
    """Replies are fetched for tweets with score >= reply_min_score."""
    tweet = _make_tweet(id="001", text="Frustrated with Jira", favorite_count=15, retweet_count=5)
    reply = _make_reply(text="Try Linear instead!")

    client = _mock_client(
        search_responses=[_search_response([tweet])],
        replies_responses=_replies_response([reply]),
    )
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
            "reply_min_score": 10,
        })

    assert len(results) == 1
    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["body"] == "Try Linear instead!"
    assert results[0].top_comments[0]["author"] == "replier"
    assert results[0].top_comments[0]["score"] == 8


@pytest.mark.anyio
async def test_no_replies_for_low_score():
    """No replies fetched for tweets below reply_min_score."""
    tweet = _make_tweet(id="001", text="Frustrated with Jira", favorite_count=3, retweet_count=1)

    client = _mock_client(search_responses=[_search_response([tweet])])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
            "reply_min_score": 10,
        })

    assert len(results) == 1
    assert results[0].top_comments == []


@pytest.mark.anyio
async def test_http_error_returns_empty():
    """HTTP errors return empty list."""
    import httpx as httpx_mod

    client = AsyncMock()
    client.get = AsyncMock(side_effect=httpx_mod.HTTPError("503 Service Unavailable"))
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
        })

    assert results == []


@pytest.mark.anyio
async def test_dedup_across_pages():
    """Duplicate tweet IDs across pages are deduped."""
    tweet = _make_tweet(id="001", text="Frustrated with Jira")

    client = _mock_client(search_responses=[
        _search_response([tweet], cursor="page2"),
        _search_response([tweet]),  # same tweet again
    ])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
            "max_pages": 2,
        })

    assert len(results) == 1


@pytest.mark.anyio
async def test_metadata_extra_populated():
    """metadata_extra contains quote_count, view_count, hashtags."""
    tweet = _make_tweet(
        id="001", text="Frustrated with dev tools",
        quote_count=3, view_count="5000",
        hashtags=["buildinpublic", "saas"],
    )

    client = _mock_client(search_responses=[_search_response([tweet])])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
        })

    assert results[0].metadata_extra["quote_count"] == 3
    assert results[0].metadata_extra["view_count"] == "5000"
    assert results[0].metadata_extra["hashtags"] == ["buildinpublic", "saas"]


@pytest.mark.anyio
async def test_language_from_config():
    """Language is taken from source_config, not tweet lang field."""
    tweet = _make_tweet(id="001", text="受不了这个工具", lang="zh")

    client = _mock_client(search_responses=[_search_response([tweet])])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "pain_points_zh",
            "language": "zh",
        })

    assert results[0].language == "zh"


@pytest.mark.anyio
async def test_empty_search_returns_empty():
    """Empty search results return empty list."""
    client = _mock_client(search_responses=[_search_response([])])
    collector = _collector()

    with _patch_collector(client):
        results = await collector.collect({
            "identifier": "test query",
            "community": "test",
        })

    assert results == []
