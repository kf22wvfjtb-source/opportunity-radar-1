import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.v2ex_collector import V2EXCollector


# ── Fixtures ────────────────────────────────────────────────────────────


def _make_topic(
    topic_id: int = 100001,
    title: str = "这个工具太难用了，有没有替代品",
    content: str = "折腾了半天还是不行",
    node_name: str = "python",
    replies: int = 10,
    username: str = "test_user",
    created: float | None = None,
) -> dict:
    if created is None:
        created = time.time() - 3600  # default: 1 hour ago
    return {
        "id": topic_id,
        "title": title,
        "content": content,
        "url": f"https://www.v2ex.com/t/{topic_id}",
        "node": {"name": node_name},
        "replies": replies,
        "member": {"username": username},
        "created": created,
    }


def _mock_response(data, status_code: int = 200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = data
    resp.raise_for_status = MagicMock()
    if status_code >= 400:
        import httpx
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "error", request=MagicMock(), response=resp
        )
    return resp


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["难用", "替代品", "痛点", "折腾", "吐槽"],
        negative=["招聘", "求职"],
    )


# ── Normalize topic ─────────────────────────────────────────────────────


class TestNormalizeTopic:
    def test_basic(self):
        collector = V2EXCollector(token="tok", keyword_filter=_kf())
        topic = _make_topic()
        result = collector._normalize_topic(topic)

        assert result["id"] == 100001
        assert result["title"] == "这个工具太难用了，有没有替代品"
        assert result["node_name"] == "python"
        assert result["member"] == "test_user"

    def test_content_rendered_fallback(self):
        collector = V2EXCollector(token="tok", keyword_filter=_kf())
        topic = {"id": 1, "content": "", "content_rendered": "<p>渲染内容</p>"}
        result = collector._normalize_topic(topic)
        assert result["content"] == "<p>渲染内容</p>"

    def test_non_dict_node(self):
        collector = V2EXCollector(token="tok", keyword_filter=_kf())
        topic = {"id": 1, "node": "not_a_dict"}
        result = collector._normalize_topic(topic)
        assert result["node_name"] == ""

    def test_non_dict_member(self):
        collector = V2EXCollector(token="tok", keyword_filter=_kf())
        topic = {"id": 1, "member": "not_a_dict"}
        result = collector._normalize_topic(topic)
        assert result["member"] == "[unknown]"

    def test_missing_url(self):
        collector = V2EXCollector(token="tok", keyword_filter=_kf())
        topic = {"id": 42}
        result = collector._normalize_topic(topic)
        assert result["url"] == "https://www.v2ex.com/t/42"


# ── Routing tests ────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_hot_route():
    """identifier='hot' should call _fetch_hot_topics."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    topics = [_make_topic(1, "这个工具太难用了")]
    mock_resp = _mock_response(topics)

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot", "hot_limit": 10})

    assert len(results) == 1
    # Verify hot endpoint was called (v1 public API)
    call_url = mock_client.get.call_args_list[0].args[0]
    assert "topics/hot.json" in call_url


@pytest.mark.anyio
async def test_collect_latest_route():
    """identifier='latest' should call _fetch_latest_topics."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    topics = [_make_topic(2, "吐槽一下某工具")]
    mock_resp = _mock_response(topics)

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "latest", "hot_limit": 10})

    assert len(results) == 1
    call_url = mock_client.get.call_args_list[0].args[0]
    assert "topics/latest.json" in call_url


@pytest.mark.anyio
async def test_collect_node_route():
    """Custom node identifier should call _fetch_topics."""
    collector = V2EXCollector(token="tok", keyword_filter=_kf())

    node_resp = _mock_response({"result": [_make_topic(3, "痛点分享")]})
    replies_resp = _mock_response({"result": []})

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "nodes/" in url:
                # Simulate pagination: only page 1 has data
                page = kwargs.get("params", {}).get("p", 1)
                if page > 1:
                    return _mock_response({"result": []})
                return node_resp
            if "replies" in url:
                return replies_resp
            return _mock_response([])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "python", "hot_limit": 10})

    assert len(results) == 1


# ── Keyword filter ───────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_keyword_filter():
    """Filter should keep matching and exclude non-matching topics."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    topics = [
        _make_topic(1, "这个工具太难用了", "折腾了半天"),
        _make_topic(2, "今天天气不错", "没什么事"),
        _make_topic(3, "招聘高级工程师", "求职"),
    ]
    mock_resp = _mock_response(topics)

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot"})

    # topic 1: no negative → kept
    # topic 2: no negative → kept (filter only blocks negatives)
    # topic 3: "招聘"+"求职" negative → filtered
    assert len(results) == 2
    assert results[0].source_id == "v2ex_1"
    assert results[1].source_id == "v2ex_2"


# ── Post fields ──────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_post_fields():
    """All CollectedPost fields should be set correctly."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    recent = time.time() - 3600
    topic = _make_topic(
        topic_id=42,
        title="痛点分享",
        content="效率太低",
        node_name="programmer",
        replies=15,
        username="alice",
        created=recent,
    )
    mock_resp = _mock_response([topic])

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot"})

    assert len(results) == 1
    post = results[0]
    assert post.source == "v2ex"
    assert post.source_id == "v2ex_42"
    assert post.community == "programmer"
    assert post.language == "zh"
    assert post.title == "痛点分享"
    assert post.score == 15  # V2EX uses reply count as score
    assert post.num_comments == 15
    assert post.author == "alice"
    assert post.posted_at == recent


# ── Timeliness filter ────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_filters_stale_topics():
    """Topics older than max_age_hours should be filtered out."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    now = time.time()
    topics = [
        _make_topic(1, "难用的新工具", created=now - 3600),       # 1h ago → kept
        _make_topic(2, "折腾了半天旧帖", created=now - 200000),   # ~56h ago → kept (within 72h)
        _make_topic(3, "很久以前的吐槽", created=now - 300000),   # ~83h ago → filtered
    ]
    mock_resp = _mock_response(topics)

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot", "max_age_hours": 72})

    assert len(results) == 2
    assert results[0].source_id == "v2ex_1"
    assert results[1].source_id == "v2ex_2"


@pytest.mark.anyio
async def test_collect_custom_max_age():
    """max_age_hours should be configurable per source."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    now = time.time()
    topics = [
        _make_topic(1, "难用的新工具", created=now - 3600),    # 1h ago → kept
        _make_topic(2, "折腾了半天", created=now - 100000),    # ~28h ago → filtered with 24h window
    ]
    mock_resp = _mock_response(topics)

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot", "max_age_hours": 24})

    assert len(results) == 1
    assert results[0].source_id == "v2ex_1"


# ── Empty content filter ─────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_skips_empty_content_low_replies():
    """Title-only posts with few replies should be skipped."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    topics = [
        _make_topic(1, "难用的工具", content="详细描述了问题", replies=0),   # has content → kept
        _make_topic(2, "折腾了半天", content="", replies=5),               # empty but 5 replies → kept
        _make_topic(3, "吐槽一下", content="", replies=0),                 # empty + 0 replies → skipped
        _make_topic(4, "痛点分享", content="", replies=1),                 # empty + 1 reply → skipped
    ]
    mock_resp = _mock_response(topics)

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot"})

    # Sorted by replies desc: topic 2 (5 replies) first, then topic 1 (0 replies)
    assert len(results) == 2
    assert results[0].source_id == "v2ex_2"
    assert results[1].source_id == "v2ex_1"


# ── Empty results ────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_empty_topics():
    """Empty API response should return empty list."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    mock_resp = _mock_response([])

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot"})

    assert results == []


@pytest.mark.anyio
async def test_collect_http_error():
    """HTTP errors should return empty list."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    mock_resp = _mock_response([], status_code=500)

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot"})

    assert results == []


# ── Replies ──────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_with_replies():
    """When token is set, replies should be fetched."""
    collector = V2EXCollector(token="my_token", keyword_filter=_kf())

    topic = _make_topic(1, "难用的工具")
    hot_resp = _mock_response([topic])
    replies_resp = _mock_response({
        "result": [
            {"member": {"username": "bob"}, "content": "同意"},
            {"member": {"username": "carol"}, "content": "确实难用"},
        ]
    })

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "replies" in url:
                return replies_resp
            return hot_resp

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("asyncio.sleep", new_callable=AsyncMock):  # skip rate limit delay
            results = await collector.collect({"identifier": "hot"})

    assert len(results) == 1
    assert len(results[0].top_comments) == 2
    assert results[0].top_comments[0]["author"] == "bob"


@pytest.mark.anyio
async def test_collect_no_token_skips_replies():
    """Without token, replies should not be fetched."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    topic = _make_topic(1, "难用的工具")
    mock_resp = _mock_response([topic])

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot"})

    assert len(results) == 1
    assert results[0].top_comments == []


# ── Community fallback ───────────────────────────────────────────────────


@pytest.mark.anyio
async def test_community_falls_back_to_identifier():
    """If node_name is empty, community should use identifier."""
    collector = V2EXCollector(token="", keyword_filter=_kf())

    topic = _make_topic(1, "难用的工具")
    topic["node"] = {}  # empty node
    mock_resp = _mock_response([topic])

    with patch("app.collectors.v2ex_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hot"})

    assert results[0].community == "hot"
