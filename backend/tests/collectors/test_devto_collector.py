import pytest
from unittest.mock import AsyncMock, patch, MagicMock

import httpx

from app.collectors.devto_collector import DevToCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "struggle"],
        negative=["hiring", "job posting"],
    )


def _make_article(
    id=1001,
    title="Why is CI/CD still so painful?",
    description="A discussion about the state of CI/CD tooling.",
    positive_reactions_count=45,
    comments_count=22,
    tag_list=None,
    published_at="2026-03-01T10:00:00Z",
    url="https://dev.to/user/article-slug",
    username="devauthor",
    reading_time_minutes=5,
    body_markdown=None,
) -> dict:
    article = {
        "id": id,
        "title": title,
        "description": description,
        "positive_reactions_count": positive_reactions_count,
        "comments_count": comments_count,
        "tag_list": tag_list or ["discuss", "devops"],
        "tags": "discuss, devops",
        "published_at": published_at,
        "url": url,
        "user": {"username": username},
        "reading_time_minutes": reading_time_minutes,
        "last_comment_at": "2026-03-01T15:00:00Z",
    }
    if body_markdown is not None:
        article["body_markdown"] = body_markdown
    return article


def _make_comment(id_code="abc", body_html="<p>Great point!</p>", username="commenter"):
    return {
        "type_of": "comment",
        "id_code": id_code,
        "created_at": "2026-03-01T12:00:00Z",
        "body_html": body_html,
        "user": {"username": username},
        "children": [],
    }


def _mock_resp(json_data, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    return resp


# ── Existing tests (updated for body fetch) ──────────────────────────────


@pytest.mark.anyio
async def test_collect_discuss_daily():
    """Collect discuss articles from last day."""
    article = _make_article()
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([_make_comment()])
            if "/articles/" in url and "/articles?" not in url:
                return _mock_resp({"body_markdown": "Full body text for testing."})
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "discuss_daily", "hot_limit": 50})

    assert len(results) == 1
    post = results[0]
    assert post.source == "devto"
    assert post.source_id == "devto_1001"
    assert post.score == 45
    assert post.community == "discuss"
    assert post.language == "en"


@pytest.mark.anyio
async def test_tag_identifier():
    """Tag-based identifier like 'tag:productivity' works and uses top=1."""
    article = _make_article(tag_list=["productivity"])
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        captured_params = {}

        async def mock_get(url, **kwargs):
            params = kwargs.get("params", {})
            if "/articles" in url and "/articles/" not in url:
                captured_params.update(params)
                return _mock_resp([article])
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/" in url:
                return _mock_resp({"body_markdown": "Body."})
            return _mock_resp([])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "tag:productivity", "hot_limit": 50})

    assert len(results) == 1
    assert captured_params.get("tag") == "productivity"
    assert captured_params.get("top") == 1


@pytest.mark.anyio
async def test_negative_keyword_filters():
    """Articles matching negative keywords are excluded."""
    article = _make_article(title="We're hiring frontend developers", description="Job posting")
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/" in url and "/articles?" not in url:
                return _mock_resp({"body_markdown": "We are hiring developers."})
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "discuss_daily", "hot_limit": 50})

    assert len(results) == 0


@pytest.mark.anyio
async def test_comments_fetched_for_high_engagement():
    """Comments are fetched for articles with comments_count >= threshold."""
    article = _make_article(comments_count=15)
    comments = [_make_comment(id_code=f"c{i}") for i in range(5)]
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp(comments)
            if "/articles/" in url and "/articles?" not in url:
                return _mock_resp({"body_markdown": "Body text."})
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "discuss_daily", "hot_limit": 50})

    assert len(results) == 1
    assert len(results[0].top_comments) == 5


@pytest.mark.anyio
async def test_http_error_returns_empty():
    """HTTP errors result in empty list."""
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("timeout"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "discuss_daily", "hot_limit": 50})

    assert results == []


# ── New tests for engagement filter + body fetch ─────────────────────────


@pytest.mark.anyio
async def test_engagement_filter_drops_zero_engagement():
    """Articles with zero reactions AND zero comments are dropped."""
    kept = _make_article(id=1, positive_reactions_count=2, comments_count=0)
    dropped = _make_article(id=2, positive_reactions_count=0, comments_count=0)
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/" in url and "/articles?" not in url:
                return _mock_resp({"body_markdown": "Full article body content for testing."})
            return _mock_resp([kept, dropped])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "discuss_daily", "hot_limit": 50,
            "min_reactions": 1,
        })

    assert len(results) == 1
    assert results[0].source_id == "devto_1"


@pytest.mark.anyio
async def test_engagement_filter_or_logic():
    """Articles pass if reactions OR comments meet threshold."""
    no_reactions_but_comments = _make_article(id=1, positive_reactions_count=0, comments_count=3)
    reactions_but_no_comments = _make_article(id=2, positive_reactions_count=5, comments_count=0)
    collector = DevToCollector(keyword_filter=_kf())

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/" in url and "/articles?" not in url:
                return _mock_resp({"body_markdown": "Body text."})
            return _mock_resp([no_reactions_but_comments, reactions_but_no_comments])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "discuss_daily", "hot_limit": 50,
            "min_reactions": 1, "min_comments": 2,
        })

    assert len(results) == 2


@pytest.mark.anyio
async def test_body_fetch_populates_content():
    """Article body is fetched via /articles/{id} and used as content."""
    article = _make_article(id=42, positive_reactions_count=5, comments_count=1)
    collector = DevToCollector()

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/42" in url and "/articles?" not in url:
                return _mock_resp({"body_markdown": "# Full Article\n\nThis is the complete body."})
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "discuss_daily", "hot_limit": 50,
            "min_reactions": 1,
        })

    assert len(results) == 1
    assert "Full Article" in results[0].content
    assert "complete body" in results[0].content


@pytest.mark.anyio
async def test_body_fetch_fallback_to_description():
    """If body fetch fails, fall back to description."""
    article = _make_article(
        id=99, positive_reactions_count=5, comments_count=1,
        description="Short description fallback"
    )
    collector = DevToCollector()

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/comments" in url:
                return _mock_resp([])
            if "/articles/99" in url and "/articles?" not in url:
                raise httpx.HTTPError("timeout")
            return _mock_resp([article])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "discuss_daily", "hot_limit": 50,
            "min_reactions": 1,
        })

    assert len(results) == 1
    assert results[0].content == "Short description fallback"


@pytest.mark.anyio
async def test_tag_identifier_uses_top_not_rising():
    """tag: identifiers use top parameter (default 1), not state:rising."""
    article = _make_article(tag_list=["startup"], positive_reactions_count=3)
    collector = DevToCollector()

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        captured_params = {}

        async def mock_get(url, **kwargs):
            params = kwargs.get("params", {})
            if "/articles" in url and "/articles/" not in url:
                captured_params.update(params)
                return _mock_resp([article])
            if "/articles/" in url:
                return _mock_resp({"body_markdown": "Body"})
            return _mock_resp([])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        await collector.collect({
            "identifier": "tag:startup", "hot_limit": 50,
            "min_reactions": 1,
        })

    assert captured_params.get("tag") == "startup"
    assert captured_params.get("top") == 1
    assert "state" not in captured_params


@pytest.mark.anyio
async def test_tag_identifier_respects_top_override():
    """source_config 'top' overrides the default for tag: identifiers."""
    article = _make_article(tag_list=["saas"], positive_reactions_count=3)
    collector = DevToCollector()

    with patch("app.collectors.devto_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        captured_params = {}

        async def mock_get(url, **kwargs):
            params = kwargs.get("params", {})
            if "/articles" in url and "/articles/" not in url:
                captured_params.update(params)
                return _mock_resp([article])
            if "/articles/" in url:
                return _mock_resp({"body_markdown": "Body"})
            return _mock_resp([])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        await collector.collect({
            "identifier": "tag:saas", "hot_limit": 40,
            "top": 3, "min_reactions": 1,
        })

    assert captured_params.get("top") == 3
