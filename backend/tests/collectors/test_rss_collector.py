import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.rss_collector import (
    RSSCollector,
    _extract_content,
    _extract_source_id,
    _parse_timestamp,
    _strip_html_tags,
)

# ── Helper function tests ──────────────────────────────────────────────

SAMPLE_RSS = """\
<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Test Feed</title>
    <item>
      <title>痛点：工具太难用了</title>
      <link>https://example.com/1</link>
      <guid>item-001</guid>
      <description>&lt;p&gt;这个工具真的&lt;b&gt;太难用&lt;/b&gt;了&lt;/p&gt;</description>
      <author>author1</author>
      <pubDate>Mon, 01 Jan 2024 12:00:00 GMT</pubDate>
    </item>
    <item>
      <title>招聘：高级工程师</title>
      <link>https://example.com/2</link>
      <guid>item-002</guid>
      <description>我们正在招聘高级工程师</description>
      <author>author2</author>
      <pubDate>Mon, 01 Jan 2024 13:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Nice weather today</title>
      <link>https://example.com/3</link>
      <guid>item-003</guid>
      <description>Nothing interesting</description>
      <author>author3</author>
      <pubDate>Mon, 01 Jan 2024 14:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


class TestStripHtmlTags:
    def test_removes_tags(self):
        assert _strip_html_tags("<p>Hello <b>world</b></p>") == "Hello world"

    def test_empty_string(self):
        assert _strip_html_tags("") == ""

    def test_none_returns_empty(self):
        assert _strip_html_tags(None) == ""

    def test_no_tags(self):
        assert _strip_html_tags("plain text") == "plain text"

    def test_collapses_whitespace(self):
        assert _strip_html_tags("<p>Hello</p>  <p>World</p>") == "Hello World"

    def test_nested_tags(self):
        assert _strip_html_tags("<div><p><b>deep</b></p></div>") == "deep"


class TestParseTimestamp:
    def test_published_parsed(self):
        entry = {"published_parsed": time.gmtime(1704067200)}
        ts = _parse_timestamp(entry)
        assert ts == 1704067200.0

    def test_updated_parsed_fallback(self):
        entry = {"updated_parsed": time.gmtime(1704067200)}
        ts = _parse_timestamp(entry)
        assert ts == 1704067200.0

    def test_published_preferred_over_updated(self):
        entry = {
            "published_parsed": time.gmtime(1000000),
            "updated_parsed": time.gmtime(2000000),
        }
        ts = _parse_timestamp(entry)
        assert ts == 1000000.0

    def test_fallback_to_current_time(self):
        entry = {}
        before = time.time()
        ts = _parse_timestamp(entry)
        after = time.time()
        assert before <= ts <= after

    def test_none_parsed_falls_through(self):
        entry = {"published_parsed": None, "updated_parsed": None}
        before = time.time()
        ts = _parse_timestamp(entry)
        assert ts >= before


class TestExtractContent:
    def test_content_field(self):
        entry = {"content": [{"value": "<p>Hello <b>world</b></p>"}]}
        assert _extract_content(entry) == "Hello world"

    def test_summary_fallback(self):
        entry = {"summary": "<p>summary text</p>"}
        assert _extract_content(entry) == "summary text"

    def test_empty_entry(self):
        assert _extract_content({}) == ""

    def test_content_preferred_over_summary(self):
        entry = {
            "content": [{"value": "<p>content</p>"}],
            "summary": "<p>summary</p>",
        }
        assert _extract_content(entry) == "content"


class TestExtractSourceId:
    def test_id_field(self):
        assert _extract_source_id({"id": "abc123", "link": "http://x"}) == "abc123"

    def test_link_fallback(self):
        assert _extract_source_id({"link": "http://x"}) == "http://x"

    def test_empty(self):
        assert _extract_source_id({}) == ""


# ── URL construction tests ──────────────────────────────────────────────


class TestBuildFeedUrl:
    def test_rsshub_route(self):
        c = RSSCollector(rsshub_url="https://rsshub.example.com")
        assert c._build_feed_url("sspai/matrix") == "https://rsshub.example.com/sspai/matrix"

    def test_rsshub_route_strips_leading_slash(self):
        c = RSSCollector(rsshub_url="https://rsshub.example.com")
        assert c._build_feed_url("/sspai/matrix") == "https://rsshub.example.com/sspai/matrix"

    def test_rsshub_url_trailing_slash(self):
        c = RSSCollector(rsshub_url="https://rsshub.example.com/")
        assert c._build_feed_url("sspai/matrix") == "https://rsshub.example.com/sspai/matrix"

    def test_direct_http_url(self):
        c = RSSCollector()
        url = "http://feeds.example.com/rss"
        assert c._build_feed_url(url) == url

    def test_direct_https_url(self):
        c = RSSCollector()
        url = "https://feeds.example.com/rss"
        assert c._build_feed_url(url) == url


# ── collect() integration tests ──────────────────────────────────────────


def _mock_response(text: str, status_code: int = 200):
    resp = MagicMock()
    resp.text = text
    resp.status_code = status_code
    resp.raise_for_status = MagicMock()
    if status_code >= 400:
        import httpx
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "error", request=MagicMock(), response=resp
        )
    return resp


@pytest.mark.anyio
async def test_collect_basic():
    """Collect should parse RSS and return CollectedPost items."""
    collector = RSSCollector()

    mock_resp = _mock_response(SAMPLE_RSS)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "test/feed", "hot_limit": 10})

    assert len(results) == 3
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "rss"
    assert results[0].title == "痛点：工具太难用了"
    assert results[0].source_id == "rss_item-001"
    assert results[0].community == "test/feed"


@pytest.mark.anyio
async def test_collect_with_keyword_filter():
    """Keyword filter should remove non-matching and negative-keyword entries."""
    kf = KeywordFilter(positive=["痛点", "难用"], negative=["招聘"])
    collector = RSSCollector(keyword_filter=kf)

    mock_resp = _mock_response(SAMPLE_RSS)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "test/feed"})

    # item-001 no negative keywords → kept
    # item-002 matches "招聘" (negative) → filtered out
    # item-003 no negative keywords → kept
    # Note: should_keep() only rejects negative keywords; positive keywords are unused for filtering
    assert len(results) == 2
    assert results[0].source_id == "rss_item-001"
    assert results[1].source_id == "rss_item-003"


@pytest.mark.anyio
async def test_collect_with_keyword_filters_dict():
    """keyword_filters dict should select filter by source language."""
    zh_filter = KeywordFilter(positive=[], negative=["招聘"])
    en_filter = KeywordFilter(positive=[], negative=["weather"])
    collector = RSSCollector(keyword_filters={"zh": zh_filter, "en": en_filter})

    mock_resp = _mock_response(SAMPLE_RSS)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        # With language=en, "weather" in item-003 title should be filtered
        results = await collector.collect({"identifier": "test/feed", "language": "en"})

    assert len(results) == 2
    assert results[0].source_id == "rss_item-001"
    assert results[1].source_id == "rss_item-002"


@pytest.mark.anyio
async def test_collect_respects_limit():
    """hot_limit should cap the number of entries processed."""
    collector = RSSCollector()

    mock_resp = _mock_response(SAMPLE_RSS)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "test/feed", "hot_limit": 1})

    assert len(results) == 1


@pytest.mark.anyio
async def test_collect_http_error_returns_empty():
    """HTTP errors should return empty list, not raise."""
    collector = RSSCollector()

    mock_resp = _mock_response("", status_code=500)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "broken/feed"})

    assert results == []


@pytest.mark.anyio
async def test_collect_source_id_prefix():
    """All source_ids should start with 'rss_'."""
    collector = RSSCollector()

    mock_resp = _mock_response(SAMPLE_RSS)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "test/feed"})

    for r in results:
        assert r.source_id.startswith("rss_")


@pytest.mark.anyio
async def test_collect_default_language():
    """Default language should be 'zh' when not specified."""
    collector = RSSCollector()

    mock_resp = _mock_response(SAMPLE_RSS)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "test/feed"})

    assert all(r.language == "zh" for r in results)


@pytest.mark.anyio
async def test_collect_custom_language():
    """Language from source_config should be used."""
    collector = RSSCollector()

    mock_resp = _mock_response(SAMPLE_RSS)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "test/feed", "language": "en"})

    assert all(r.language == "en" for r in results)


@pytest.mark.anyio
async def test_collect_direct_url_community():
    """Direct URLs should use netloc as community."""
    collector = RSSCollector()

    mock_resp = _mock_response(SAMPLE_RSS)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "https://feeds.example.com/rss",
            "hot_limit": 10,
        })

    assert all(r.community == "feeds.example.com" for r in results)


@pytest.mark.anyio
async def test_collect_rss_fields():
    """RSS has no scores/comments — they should be 0/empty."""
    collector = RSSCollector()

    mock_resp = _mock_response(SAMPLE_RSS)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "test/feed"})

    for r in results:
        assert r.score == 0
        assert r.num_comments == 0
        assert r.top_comments == []


@pytest.mark.anyio
async def test_collect_long_source_id_gets_md5():
    """Source IDs longer than 250 chars should be MD5-hashed."""
    long_id_rss = """\
<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Test</title>
    <item>
      <title>Test</title>
      <guid>""" + "x" * 300 + """</guid>
      <link>https://example.com/1</link>
    </item>
  </channel>
</rss>
"""
    collector = RSSCollector()
    mock_resp = _mock_response(long_id_rss)
    with patch("app.collectors.rss_collector.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_resp)
        mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "test/feed"})

    assert len(results) == 1
    assert results[0].source_id.startswith("rss_")
    assert len(results[0].source_id) <= 250
