from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.mastodon_collector import MastodonCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["python", "automation", "tool", "buildinpublic"],
        negative=["spam", "nsfw"],
    )


def _make_api_response(statuses: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = statuses
    resp.raise_for_status = MagicMock()
    return resp


def _make_status(
    status_id: str = "12345",
    content: str = "<p>Check out this amazing Python automation tool!</p>",
    reblogs_count: int = 5,
    favourites_count: int = 10,
    replies_count: int = 3,
    username: str = "testuser",
    language: str = "en",
    created_at: str = "2026-03-01T12:00:00.000Z",
    url: str = "https://mastodon.social/@testuser/12345",
    tags: list[dict] | None = None,
) -> dict:
    return {
        "id": status_id,
        "content": content,
        "reblogs_count": reblogs_count,
        "favourites_count": favourites_count,
        "replies_count": replies_count,
        "account": {"username": username, "acct": username},
        "language": language,
        "created_at": created_at,
        "url": url,
        "tags": tags or [{"name": "buildinpublic"}],
    }


@pytest.mark.anyio
async def test_collect_tag_basic():
    """Should parse Mastodon API statuses and return CollectedPosts."""
    collector = MastodonCollector(keyword_filter=_kf())

    statuses = [
        _make_status(
            status_id="111",
            content="<p>Building a Python automation tool in public! #buildinpublic</p>",
            reblogs_count=8,
            favourites_count=20,
        ),
    ]

    with patch("app.collectors.mastodon_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(statuses))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "tag:buildinpublic", "hot_limit": 10})

    assert len(results) == 1
    assert isinstance(results[0], CollectedPost)
    assert results[0].source == "mastodon"
    assert results[0].source_id == "mastodon_111"
    assert results[0].score == 28  # reblogs + favs
    assert results[0].num_comments == 3


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for Mastodon statuses."""
    collector = MastodonCollector(keyword_filter=_kf())

    statuses = [
        _make_status(
            status_id="222",
            content="<p>New Python tool released. It does automation things very well.</p>",
            username="pydev",
            language="en",
            tags=[{"name": "python"}, {"name": "tool"}],
        ),
    ]

    with patch("app.collectors.mastodon_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(statuses))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "tag:python"})

    post = results[0]
    assert post.author == "pydev"
    assert post.community == "mastodon/#python"
    assert post.language == "en"
    assert post.metadata_extra["tags"] == ["python", "tool"]
    assert post.metadata_extra["instance"] == "https://mastodon.social"
    assert post.metadata_extra["reblogs"] == 5
    assert post.metadata_extra["favourites"] == 10


@pytest.mark.anyio
async def test_collect_html_stripping():
    """Should strip HTML tags from Mastodon content."""
    collector = MastodonCollector(keyword_filter=_kf())

    statuses = [
        _make_status(
            content="<p>Check out this <strong>Python</strong> <a href='#'>automation</a> tool!</p>",
        ),
    ]

    with patch("app.collectors.mastodon_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(statuses))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "tag:python"})

    assert len(results) == 1
    assert "<" not in results[0].content
    assert ">" not in results[0].content


@pytest.mark.anyio
async def test_collect_short_content_skipped():
    """Statuses with very short content (<10 chars) should be skipped."""
    collector = MastodonCollector(keyword_filter=_kf())

    statuses = [
        _make_status(content="<p>Hi</p>"),  # too short after strip
        _make_status(
            status_id="333",
            content="<p>This is a proper Python tool post with enough content</p>",
        ),
    ]

    with patch("app.collectors.mastodon_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(statuses))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "tag:python"})

    assert len(results) == 1
    assert results[0].source_id == "mastodon_333"


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Non-tag identifier should return empty list."""
    collector = MastodonCollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "user:someone"})
    assert results == []
