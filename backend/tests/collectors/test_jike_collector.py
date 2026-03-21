import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.jike_collector import JikeCollector, JIKE_API_BASE


# ── Fixtures ────────────────────────────────────────────────────────────


def _make_raw_post(
    post_id: str = "post_001",
    content: str = "这个工具太难用了，有没有替代品？",
    author: str = "test_user",
    like_count: int = 10,
    comment_count: int = 5,
    created_at: str | None = None,
    link_info: dict | None = None,
) -> dict:
    if created_at is None:
        # Default to 1 hour ago (within default 168h window)
        from datetime import datetime, timezone, timedelta
        dt = datetime.now(timezone.utc) - timedelta(hours=1)
        created_at = dt.isoformat().replace("+00:00", "Z")
    post = {
        "id": post_id,
        "content": content,
        "user": {"screenName": author},
        "likeCount": like_count,
        "commentCount": comment_count,
        "createdAt": created_at,
    }
    if link_info is not None:
        post["linkInfo"] = link_info
    return post


def _mock_response(data: dict, status_code: int = 200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = data

    def raise_for_status():
        if status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError(
                "error", request=MagicMock(), response=resp
            )

    resp.raise_for_status = raise_for_status
    return resp


def _make_raw_comment(
    content: str = "这是一条评论",
    author: str = "commenter",
    like_count: int = 3,
) -> dict:
    return {
        "type": "COMMENT",
        "id": f"comment_{id(content)}",
        "content": content,
        "user": {"screenName": author},
        "likeCount": like_count,
        "level": 1,
    }


# ── Token refresh tests ─────────────────────────────────────────────────


@pytest.mark.anyio
async def test_refresh_tokens_success():
    """Refresh should update both tokens and save to cache."""
    collector = JikeCollector(refresh_token="old_refresh")

    refresh_resp = _mock_response({
        "x-jike-access-token": "new_access",
        "x-jike-refresh-token": "new_refresh",
    })

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=refresh_resp)

    with patch.object(collector, "_save_cached_tokens"):
        result = await collector._refresh_tokens(mock_client)

    assert result is True
    assert collector._access_token == "new_access"
    assert collector._refresh_token == "new_refresh"


@pytest.mark.anyio
async def test_refresh_tokens_no_token():
    """Refresh with empty token should return False."""
    collector = JikeCollector(refresh_token="")
    mock_client = AsyncMock()
    result = await collector._refresh_tokens(mock_client)
    assert result is False


@pytest.mark.anyio
async def test_refresh_tokens_api_error():
    """Refresh should handle API errors gracefully."""
    collector = JikeCollector(refresh_token="some_token")

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(side_effect=Exception("network error"))

    result = await collector._refresh_tokens(mock_client)
    assert result is False


# ── Auto-refresh on 401 ─────────────────────────────────────────────────


@pytest.mark.anyio
async def test_request_with_retry_on_401():
    """401 response should trigger token refresh and retry."""
    collector = JikeCollector(refresh_token="my_refresh")
    collector._access_token = "expired_token"

    resp_401 = _mock_response({}, status_code=401)
    resp_200 = _mock_response({"data": []})

    mock_client = AsyncMock()
    mock_client.request = AsyncMock(side_effect=[resp_401, resp_200])

    with patch.object(collector, "_refresh_tokens", return_value=True) as mock_refresh:
        result = await collector._request_with_retry(
            mock_client, "POST", f"{JIKE_API_BASE}/1.0/topicFeed/list",
            json={"id": "topic1", "limit": 10},
        )

    assert result is not None
    assert result.status_code == 200
    mock_refresh.assert_called_once()


# ── Topic feed collection ────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_topic_feed():
    """Should collect and normalize posts from a topic feed."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    raw_posts = [
        _make_raw_post("p1", "痛点：这个产品太难用了", comment_count=0),
        _make_raw_post("p2", "今天天气不错", comment_count=0),
        _make_raw_post("p3", "有没有好用的效率工具推荐？", comment_count=0),
    ]

    feed_resp = _mock_response({"data": raw_posts})

    with patch("app.collectors.jike_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.request = AsyncMock(return_value=feed_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "553870e8e4b0cafb0a1bef68",
            "hot_limit": 30,
        })

    assert len(results) == 3
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "jike"
    assert results[0].source_id == "jike_p1"


@pytest.mark.anyio
async def test_collect_topic_feed_with_keyword_filter():
    """Keyword filter should remove posts matching negative keywords."""
    kf = KeywordFilter(positive=["痛点", "难用", "效率"], negative=["招聘"])
    collector = JikeCollector(refresh_token="test_token", keyword_filter=kf)
    collector._access_token = "valid_token"

    raw_posts = [
        _make_raw_post("p1", "痛点：这个产品太难用了", comment_count=0),
        _make_raw_post("p2", "今天天气不错", comment_count=0),
        _make_raw_post("p3", "招聘：高级工程师", comment_count=0),
    ]

    feed_resp = _mock_response({"data": raw_posts})

    with patch("app.collectors.jike_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.request = AsyncMock(return_value=feed_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "topic123",
            "hot_limit": 30,
        })

    # p1 kept, p2 kept (no negative match), p3 filtered (招聘)
    assert len(results) == 2
    assert results[0].source_id == "jike_p1"
    assert results[1].source_id == "jike_p2"


# ── Search mode collection ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_search_mode():
    """search: prefix should route to search endpoint."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    search_resp = _mock_response({
        "data": {
            "items": [
                {**_make_raw_post("s1", "效率工具分享：这个工具很好用", comment_count=0), "type": "ORIGINAL_POST"},
                {**_make_raw_post("s2", "又一个效率工具推荐", comment_count=0), "type": "ORIGINAL_POST"},
            ]
        }
    })

    with patch("app.collectors.jike_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.request = AsyncMock(return_value=search_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "search:效率工具",
            "hot_limit": 30,
        })

    assert len(results) == 2
    assert results[0].community == "jike/search:效率工具"
    call_args = mock_client.request.call_args
    assert "search/integrate" in call_args.args[1]


# ── No refresh token ────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_no_refresh_token():
    """Missing refresh token should return empty results."""
    collector = JikeCollector(refresh_token="")
    results = await collector.collect({"identifier": "topic123"})
    assert results == []


# ── Post normalization ───────────────────────────────────────────────────


class TestNormalizePost:
    def test_basic_post(self):
        collector = JikeCollector(refresh_token="tok")
        raw = _make_raw_post()
        post = collector._normalize_post(raw, "jike/topic:test")

        assert post is not None
        assert post.source == "jike"
        assert post.source_id == "jike_post_001"
        assert post.language == "zh"
        assert post.author == "test_user"
        assert post.score == 10
        assert post.num_comments == 5
        assert post.top_comments == []

    def test_normalize_with_comments(self):
        collector = JikeCollector(refresh_token="tok")
        raw = _make_raw_post()
        comments = [
            {"author": "user1", "body": "这个确实难用", "score": 5},
            {"author": "user2", "body": "试试XX工具", "score": 3},
        ]
        post = collector._normalize_post(raw, "test", comments=comments)
        assert post is not None
        assert len(post.top_comments) == 2
        assert post.top_comments[0]["author"] == "user1"

    def test_no_id_returns_none(self):
        collector = JikeCollector(refresh_token="tok")
        raw = {"content": "hello", "user": {"screenName": "u"}}
        assert collector._normalize_post(raw, "test") is None

    def test_link_info_url(self):
        collector = JikeCollector(refresh_token="tok")
        raw = _make_raw_post(link_info={"linkUrl": "https://example.com/article"})
        post = collector._normalize_post(raw, "test")
        assert post is not None
        assert post.url == "https://example.com/article"

    def test_default_url_without_link_info(self):
        collector = JikeCollector(refresh_token="tok")
        raw = _make_raw_post(post_id="abc123")
        post = collector._normalize_post(raw, "test")
        assert post is not None
        assert post.url == "https://m.okjike.com/originalPosts/abc123"

    def test_title_from_first_line(self):
        collector = JikeCollector(refresh_token="tok")
        raw = _make_raw_post(content="第一行标题\n第二行内容\n第三行")
        post = collector._normalize_post(raw, "test")
        assert post is not None
        assert post.title == "第一行标题"
        assert "第二行内容" in post.content

    def test_title_truncated_at_100_chars(self):
        collector = JikeCollector(refresh_token="tok")
        long_line = "x" * 200
        raw = _make_raw_post(content=long_line)
        post = collector._normalize_post(raw, "test")
        assert post is not None
        assert len(post.title) == 100


# ── Timestamp parsing ────────────────────────────────────────────────────


class TestParseTimestamp:
    def test_iso_with_z(self):
        ts = JikeCollector._parse_timestamp("2024-01-15T08:30:00.000Z")
        assert abs(ts - 1705307400) < 2

    def test_iso_with_offset(self):
        ts = JikeCollector._parse_timestamp("2024-01-15T08:30:00+08:00")
        assert ts > 0

    def test_none_returns_current(self):
        before = time.time()
        ts = JikeCollector._parse_timestamp(None)
        assert ts >= before

    def test_empty_returns_current(self):
        before = time.time()
        ts = JikeCollector._parse_timestamp("")
        assert ts >= before

    def test_invalid_returns_current(self):
        before = time.time()
        ts = JikeCollector._parse_timestamp("not-a-date")
        assert ts >= before


# ── source_id ────────────────────────────────────────────────────────────


class TestSourceId:
    def test_source_id_format(self):
        collector = JikeCollector(refresh_token="tok")
        raw = _make_raw_post(post_id="abc_123")
        post = collector._normalize_post(raw, "test")
        assert post is not None
        assert post.source_id == "jike_abc_123"


# ── Community naming ─────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_community_naming_topic():
    """Topic mode should set community to 'jike/topic:<id>'."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    feed_resp = _mock_response({"data": [_make_raw_post(comment_count=0)]})

    with patch("app.collectors.jike_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.request = AsyncMock(return_value=feed_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "topic_abc"})

    assert results[0].community == "jike/topic:topic_abc"


@pytest.mark.anyio
async def test_community_naming_search():
    """Search mode should set community to 'jike/search:<keyword>'."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    search_resp = _mock_response({"data": {"items": [
        {**_make_raw_post(comment_count=0), "type": "ORIGINAL_POST"}
    ]}})

    with patch("app.collectors.jike_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.request = AsyncMock(return_value=search_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:产品吐槽"})

    assert results[0].community == "jike/search:产品吐槽"


# ── Comment fetching ─────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_fetch_comments():
    """Should fetch and normalize top-level comments."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    comment_resp = _mock_response({
        "data": [
            _make_raw_comment("确实太难用了", "user_a", 5),
            _make_raw_comment("试试另一个工具", "user_b", 2),
        ]
    })

    mock_client = AsyncMock()
    mock_client.request = AsyncMock(return_value=comment_resp)
    sem = __import__("asyncio").Semaphore(3)

    comments = await collector._fetch_comments(mock_client, "post_001", 10, sem)

    assert len(comments) == 2
    assert comments[0]["author"] == "user_a"
    assert comments[0]["body"] == "确实太难用了"
    assert comments[0]["score"] == 5


@pytest.mark.anyio
async def test_fetch_comments_empty():
    """Empty comment list should return []."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    comment_resp = _mock_response({"data": []})

    mock_client = AsyncMock()
    mock_client.request = AsyncMock(return_value=comment_resp)
    sem = __import__("asyncio").Semaphore(3)

    comments = await collector._fetch_comments(mock_client, "post_001", 10, sem)
    assert comments == []


@pytest.mark.anyio
async def test_fetch_comments_api_failure():
    """Comment fetch failure should return [] gracefully."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    mock_client = AsyncMock()
    mock_client.request = AsyncMock(return_value=None)
    sem = __import__("asyncio").Semaphore(3)

    with patch.object(collector, "_request_with_retry", return_value=None):
        comments = await collector._fetch_comments(mock_client, "post_001", 10, sem)
    assert comments == []


@pytest.mark.anyio
async def test_collect_with_comments():
    """Posts with commentCount > 0 should have comments fetched."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    raw_posts = [
        _make_raw_post("p1", "这个工具太难用了", comment_count=3),
        _make_raw_post("p2", "今天天气不错", comment_count=0),
    ]

    feed_resp = _mock_response({"data": raw_posts})
    comment_resp = _mock_response({
        "data": [_make_raw_comment("确实难用", "commenter1", 5)]
    })

    with patch("app.collectors.jike_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        # Feed request and comment request both go through request_with_retry
        mock_client.request = AsyncMock(side_effect=[feed_resp, comment_resp])
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "topic_abc",
            "hot_limit": 30,
            "max_age_hours": 0,  # disable age filter for test
        })

    assert len(results) == 2
    # p1 has comments
    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["body"] == "确实难用"
    # p2 has no comments (commentCount=0, not fetched)
    assert results[1].top_comments == []


# ── Timeliness filtering ────────────────────────────────────────────────


@pytest.mark.anyio
async def test_timeliness_filter():
    """Posts older than max_age_hours should be filtered out."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    raw_posts = [
        _make_raw_post("p_recent", "刚发的帖子"),  # default: 1h ago
        _make_raw_post("p_old", "很久以前的帖子", created_at="2020-01-01T00:00:00.000Z"),
    ]

    feed_resp = _mock_response({"data": raw_posts})

    with patch("app.collectors.jike_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.request = AsyncMock(return_value=feed_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "topic_abc",
            "hot_limit": 30,
            "max_age_hours": 168,  # 7 days
        })

    # Only recent post should pass
    assert len(results) == 1
    assert results[0].source_id == "jike_p_recent"


@pytest.mark.anyio
async def test_timeliness_filter_disabled():
    """max_age_hours=0 should disable timeliness filtering."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    raw_posts = [
        _make_raw_post("p1", "刚发的帖子"),
        _make_raw_post("p2", "很久以前的帖子", created_at="2020-01-01T00:00:00.000Z"),
    ]

    feed_resp = _mock_response({"data": raw_posts})

    with patch("app.collectors.jike_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.request = AsyncMock(return_value=feed_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "topic_abc",
            "hot_limit": 30,
            "max_age_hours": 0,
        })

    assert len(results) == 2


# ── Initial token refresh on collect ─────────────────────────────────────


@pytest.mark.anyio
async def test_collect_triggers_refresh_when_no_access_token():
    """collect() should auto-refresh if access_token is empty."""
    with patch("app.collectors.jike_collector.TOKEN_CACHE_PATH") as mock_path:
        mock_path.exists.return_value = False
        collector = JikeCollector(refresh_token="my_refresh")
    assert collector._access_token == ""

    refresh_resp = _mock_response({
        "x-jike-access-token": "fresh_access",
        "x-jike-refresh-token": "fresh_refresh",
    })
    feed_resp = _mock_response({"data": [_make_raw_post(comment_count=0)]})

    with patch("app.collectors.jike_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(return_value=refresh_resp)
        mock_client.request = AsyncMock(return_value=feed_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch.object(collector, "_save_cached_tokens"):
            results = await collector.collect({"identifier": "topic1"})

    assert len(results) == 1
    assert collector._access_token == "fresh_access"


# ── Comment body truncation ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_comment_body_truncated_at_500():
    """Long comment bodies should be truncated to 500 chars."""
    collector = JikeCollector(refresh_token="test_token")
    collector._access_token = "valid_token"

    long_body = "x" * 1000
    comment_resp = _mock_response({
        "data": [_make_raw_comment(long_body, "user", 1)]
    })

    mock_client = AsyncMock()
    mock_client.request = AsyncMock(return_value=comment_resp)
    sem = __import__("asyncio").Semaphore(3)

    comments = await collector._fetch_comments(mock_client, "post_001", 10, sem)

    assert len(comments) == 1
    assert len(comments[0]["body"]) == 500
