import re

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.lobsters_collector import LobstersCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "wish there was"],
        negative=["hiring", "job posting"],
    )


# ── Test data helpers ─────────────────────────────────────────────────────


def _make_list_story(
    short_id="abc123",
    title="Why debugging is painful",
    description="A look at common debugging frustrations.",
    url="https://example.com/article",
    score=25,
    flags=0,
    comment_count=8,
    tags=None,
    created_at="2026-03-01T10:00:00.000-06:00",
    submitter_user="devuser",
) -> dict:
    """Return a story dict matching the Lobsters *list* endpoint format.

    List endpoints (/hottest.json, /t/{tag}.json) do NOT include a
    ``comments`` key, and ``submitter_user`` is always a plain string.
    """
    return {
        "short_id": short_id,
        "short_id_url": f"https://lobste.rs/s/{short_id}",
        "created_at": created_at,
        "title": title,
        "url": url,
        "score": score,
        "flags": flags,
        "comment_count": comment_count,
        "description": description,
        "comments_url": f"https://lobste.rs/s/{short_id}/why_debugging_is_painful",
        "submitter_user": submitter_user,
        "tags": tags or ["debugging", "practices"],
    }


def _make_detail_story(
    short_id="abc123",
    title="Why debugging is painful",
    description="A look at common debugging frustrations.",
    url="https://example.com/article",
    score=25,
    flags=0,
    comment_count=8,
    tags=None,
    created_at="2026-03-01T10:00:00.000-06:00",
    submitter_user="devuser",
    comments=None,
) -> dict:
    """Return a story dict matching the Lobsters *detail* endpoint format.

    Detail endpoint (/s/{short_id}.json) includes the ``comments`` list.
    Delegates to ``_make_list_story`` and adds the comments field.
    """
    base = _make_list_story(
        short_id=short_id, title=title, description=description,
        url=url, score=score, flags=flags, comment_count=comment_count,
        tags=tags, created_at=created_at, submitter_user=submitter_user,
    )
    base["comments"] = comments or []
    return base


def _make_comment(
    short_id="cmt001",
    comment_plain="This is so frustrating, I wish there was a better tool.",
    score=12,
    depth=0,
    commenting_user="commenter1",
    is_deleted=False,
    is_moderated=False,
) -> dict:
    return {
        "short_id": short_id,
        "short_id_url": f"https://lobste.rs/c/{short_id}",
        "created_at": "2026-03-01T12:00:00.000-06:00",
        "last_edited_at": None,
        "is_deleted": is_deleted,
        "is_moderated": is_moderated,
        "score": score,
        "flags": 0,
        "depth": depth,
        "parent_comment": None,
        "comment": f"<p>{comment_plain}</p>",
        "comment_plain": comment_plain,
        "commenting_user": commenting_user,
    }


def _mock_resp(json_data, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    return resp


def _build_mock_client(
    list_stories: list[dict],
    detail_map: dict[str, dict] | None = None,
):
    """Build an async mock client that routes list vs detail endpoints.

    - GET to ``/s/{short_id}.json`` -> detail_map[short_id]
    - All other GET -> list_stories

    If *detail_map* is None, auto-builds one from *list_stories* with empty
    comments for each story.
    """
    if detail_map is None:
        detail_map = {
            s["short_id"]: _make_detail_story(
                short_id=s["short_id"],
                title=s.get("title", ""),
                description=s.get("description", ""),
                url=s.get("url", ""),
                score=s.get("score", 0),
                flags=s.get("flags", 0),
                comment_count=s.get("comment_count", 0),
                tags=s.get("tags"),
                created_at=s.get("created_at", "2026-03-01T10:00:00.000-06:00"),
                submitter_user=s.get("submitter_user", "devuser"),
                comments=[],
            )
            for s in list_stories
        }

    # Pattern to match detail endpoint: /s/<short_id>.json
    _detail_re = re.compile(r"/s/([^/]+)\.json$")

    async def mock_get(url, **kwargs):
        m = _detail_re.search(str(url))
        if m:
            short_id = m.group(1)
            if short_id in detail_map:
                return _mock_resp(detail_map[short_id])
            # Unknown detail id -> 404
            raise Exception(f"Detail not found: {short_id}")
        # List endpoint
        return _mock_resp(list_stories)

    mock_client = AsyncMock()
    mock_client.get = mock_get
    return mock_client


# ── Tests ─────────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    """Prevent real asyncio.sleep in all tests for speed."""
    monkeypatch.setattr("app.collectors.lobsters_collector.asyncio.sleep", AsyncMock())


@pytest.mark.anyio
async def test_collect_hottest_basic():
    """Collect from hottest endpoint returns correct CollectedPost objects
    with comments fetched from the detail endpoint."""
    list_story = _make_list_story()
    detail_story = _make_detail_story(
        comments=[
            _make_comment(short_id="c1", score=15),
            _make_comment(short_id="c2", score=3, depth=1),  # nested -- excluded
            _make_comment(short_id="c3", score=8, depth=0),
        ]
    )

    mock_client = _build_mock_client(
        [list_story], detail_map={"abc123": detail_story}
    )
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 1
    post = results[0]
    assert post.source == "lobsters"
    assert post.source_id == "lobsters_abc123"
    assert post.title == "Why debugging is painful"
    assert post.score == 25
    assert post.community == "debugging,practices"
    assert post.language == "en"
    # Only top-level (depth=0) comments included
    assert len(post.top_comments) == 2
    assert post.top_comments[0]["score"] == 15  # sorted by score desc


@pytest.mark.anyio
async def test_collect_tag_endpoint():
    """Tag-based identifiers use /t/{tag}.json endpoint."""
    list_story = _make_list_story(short_id="def456", tags=["devops"])

    collected_urls: list[str] = []

    async def tracking_get(url, **kwargs):
        collected_urls.append(str(url))
        detail_re = re.compile(r"/s/([^/]+)\.json$")
        m = detail_re.search(str(url))
        if m:
            return _mock_resp(
                _make_detail_story(short_id="def456", tags=["devops"])
            )
        return _mock_resp([list_story])

    mock_client = AsyncMock()
    mock_client.get = tracking_get
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "devops", "hot_limit": 25})

    assert len(results) == 1
    assert results[0].community == "devops"
    # Verify list endpoint used the tag URL
    list_urls = [u for u in collected_urls if "/t/devops.json" in u]
    assert len(list_urls) >= 1


@pytest.mark.anyio
async def test_negative_keyword_filters_story():
    """Stories matching negative keywords are excluded before detail fetch."""
    list_story = _make_list_story(
        title="We're hiring senior devops engineers",
        description="Job posting for...",
    )

    # Track whether detail endpoint is called (it should NOT be)
    detail_called = False

    async def tracking_get(url, **kwargs):
        nonlocal detail_called
        detail_re = re.compile(r"/s/([^/]+)\.json$")
        if detail_re.search(str(url)):
            detail_called = True
            return _mock_resp(_make_detail_story())
        return _mock_resp([list_story])

    mock_client = AsyncMock()
    mock_client.get = tracking_get
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 0
    assert not detail_called, "Detail fetch should not be called for filtered stories"


@pytest.mark.anyio
async def test_min_score_filter():
    """Stories below min_score are excluded before detail fetch."""
    low = _make_list_story(short_id="low1", score=1, title="Low signal")
    high = _make_list_story(short_id="hi1", score=20, title="High signal pain point")

    # Only the high-score story should trigger a detail fetch
    detail_ids_fetched: list[str] = []

    async def tracking_get(url, **kwargs):
        detail_re = re.compile(r"/s/([^/]+)\.json$")
        m = detail_re.search(str(url))
        if m:
            sid = m.group(1)
            detail_ids_fetched.append(sid)
            return _mock_resp(_make_detail_story(short_id=sid))
        return _mock_resp([low, high])

    mock_client = AsyncMock()
    mock_client.get = tracking_get
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "hottest", "hot_limit": 50, "min_score": 5,
        })

    assert len(results) == 1
    assert results[0].source_id == "lobsters_hi1"
    assert "low1" not in detail_ids_fetched
    assert "hi1" in detail_ids_fetched


@pytest.mark.anyio
async def test_deleted_comments_excluded():
    """Deleted and moderated comments are excluded from top_comments."""
    list_story = _make_list_story()
    detail_story = _make_detail_story(
        comments=[
            _make_comment(short_id="c1", score=10, is_deleted=True),
            _make_comment(short_id="c2", score=8, is_moderated=True),
            _make_comment(short_id="c3", score=5),
        ]
    )

    mock_client = _build_mock_client(
        [list_story], detail_map={"abc123": detail_story}
    )
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 1
    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["body"] == "This is so frustrating, I wish there was a better tool."


@pytest.mark.anyio
async def test_pagination():
    """Multiple pages are fetched when pages config > 1, with detail
    fetches for all candidate stories."""
    page1 = [_make_list_story(short_id=f"p1_{i}") for i in range(25)]
    page2 = [_make_list_story(short_id=f"p2_{i}") for i in range(10)]
    all_stories = page1 + page2

    list_call_count = 0

    async def mock_get(url, **kwargs):
        nonlocal list_call_count
        detail_re = re.compile(r"/s/([^/]+)\.json$")
        m = detail_re.search(str(url))
        if m:
            sid = m.group(1)
            return _mock_resp(_make_detail_story(short_id=sid))
        # List endpoint — paginate
        list_call_count += 1
        page = kwargs.get("params", {}).get("page", 1)
        if page == 1:
            return _mock_resp(page1)
        return _mock_resp(page2)

    mock_client = AsyncMock()
    mock_client.get = mock_get
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "hottest", "hot_limit": 100, "pages": 2,
        })

    assert len(results) == 35  # 25 + 10
    assert list_call_count == 2


@pytest.mark.anyio
async def test_http_error_returns_empty():
    """HTTP errors during list fetch result in empty list, not exception."""
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("Connection refused"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert results == []


@pytest.mark.anyio
async def test_detail_fetch_failure_returns_post_without_comments():
    """If detail endpoint fails, post is still returned with empty comments."""
    list_story = _make_list_story(comment_count=10)

    async def mock_get(url, **kwargs):
        url_str = str(url)
        if re.search(r"/s/[^/]+\.json$", url_str):
            raise Exception("Timeout")
        return _mock_resp([list_story])

    mock_client = AsyncMock()
    mock_client.get = mock_get
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 1
    assert results[0].top_comments == []  # graceful degradation
    assert results[0].num_comments == 10  # preserved from list data


@pytest.mark.anyio
async def test_max_age_hours_filters_old_posts():
    """Posts older than max_age_hours are excluded."""
    from datetime import datetime, timedelta, timezone

    recent = datetime.now(timezone.utc) - timedelta(hours=12)
    old = datetime.now(timezone.utc) - timedelta(hours=500)

    recent_story = _make_list_story(
        short_id="new1",
        title="Recent pain point discussion",
        created_at=recent.isoformat(),
    )
    old_story = _make_list_story(
        short_id="old1",
        title="Ancient pain point discussion",
        created_at=old.isoformat(),
    )
    mock_client = _build_mock_client([recent_story, old_story])
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "ask", "hot_limit": 50, "max_age_hours": 336,
        })

    assert len(results) == 1
    assert results[0].source_id == "lobsters_new1"
