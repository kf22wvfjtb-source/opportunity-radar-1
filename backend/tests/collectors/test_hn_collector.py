import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.hn_collector import HNCollector


# ── Fixtures ────────────────────────────────────────────────────────────


def _make_story(
    story_id: int = 1001,
    title: str = "I'm frustrated with current CI/CD tools",
    text: str = "",
    url: str = "https://example.com/article",
    score: int = 150,
    descendants: int = 42,
    by: str = "pg",
    time_val: float = 1705307400.0,
    kids: list[int] | None = None,
) -> dict:
    story = {
        "id": story_id,
        "type": "story",
        "title": title,
        "text": text,
        "url": url,
        "score": score,
        "descendants": descendants,
        "by": by,
        "time": time_val,
    }
    if kids is not None:
        story["kids"] = kids
    return story


def _make_comment(
    comment_id: int = 2001,
    text: str = "I agree, this is a pain point",
    by: str = "commenter",
    deleted: bool = False,
) -> dict:
    comment = {
        "id": comment_id,
        "type": "comment",
        "text": text,
        "by": by,
    }
    if deleted:
        comment["deleted"] = True
    return comment


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "struggle", "alternative to"],
        negative=["hiring", "job posting"],
    )


# ── Story ID fetching ───────────────────────────────────────────────────


@pytest.mark.anyio
async def test_fetch_story_ids():
    """Should fetch and limit story IDs from endpoint."""
    collector = HNCollector(keyword_filter=_kf())

    mock_resp = MagicMock()
    mock_resp.json.return_value = [1, 2, 3, 4, 5]
    mock_resp.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_resp)

    ids = await collector._fetch_story_ids(mock_client, "topstories", limit=3)
    assert ids == [1, 2, 3]


@pytest.mark.anyio
async def test_fetch_story_ids_http_error():
    """HTTP errors should return empty list."""
    collector = HNCollector(keyword_filter=_kf())

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(side_effect=Exception("network error"))

    ids = await collector._fetch_story_ids(mock_client, "topstories", limit=10)
    assert ids == []


# ── Item fetching ────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_fetch_item_success():
    """Should return parsed JSON for a valid item."""
    collector = HNCollector(keyword_filter=_kf())

    story = _make_story()
    mock_resp = MagicMock()
    mock_resp.json.return_value = story
    mock_resp.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(return_value=mock_resp)

    item = await collector._fetch_item(mock_client, 1001)
    assert item == story


@pytest.mark.anyio
async def test_fetch_item_failure():
    """Failed fetch should return None."""
    collector = HNCollector(keyword_filter=_kf())

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(side_effect=Exception("404"))

    item = await collector._fetch_item(mock_client, 9999)
    assert item is None


# ── Comment fetching ─────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_fetch_comments():
    """Should fetch and filter comments, skipping deleted ones."""
    collector = HNCollector(keyword_filter=_kf())

    story = _make_story(kids=[2001, 2002, 2003])
    comments = [
        _make_comment(2001, "Great post!"),
        _make_comment(2002, "Deleted comment", deleted=True),
        _make_comment(2003, "I agree"),
    ]

    mock_client = AsyncMock()

    async def mock_fetch(client, item_id):
        idx = {2001: 0, 2002: 1, 2003: 2}.get(item_id)
        return comments[idx] if idx is not None else None

    with patch.object(collector, "_fetch_item", side_effect=mock_fetch):
        result = await collector._fetch_comments(mock_client, story)

    # Deleted comment should be excluded
    assert len(result) == 2
    assert result[0]["body"] == "Great post!"
    assert result[0]["author"] == "commenter"
    assert result[0]["score"] == 0  # HN comments have no visible scores


@pytest.mark.anyio
async def test_fetch_comments_no_kids():
    """Story with no kids should return empty list."""
    collector = HNCollector(keyword_filter=_kf())
    story = _make_story(kids=None)
    story.pop("kids", None)

    mock_client = AsyncMock()
    result = await collector._fetch_comments(mock_client, story)
    assert result == []


# ── Full collect() ───────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_basic():
    """Should collect stories, apply keyword filter, and return CollectedPosts."""
    collector = HNCollector(keyword_filter=_kf())

    stories = [
        _make_story(1001, "I'm frustrated with current tools", kids=[]),
        _make_story(1002, "Nice weather today", kids=[]),  # no match
        _make_story(1003, "Looking for alternative to Jira", kids=[]),
    ]

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = [1001, 1002, 1003]
    mock_ids_resp.raise_for_status = MagicMock()

    def make_story_resp(story):
        resp = MagicMock()
        resp.json.return_value = story
        resp.raise_for_status = MagicMock()
        return resp

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        # First call is story IDs, subsequent are individual stories
        async def mock_get(url, **kwargs):
            if "topstories" in url:
                return mock_ids_resp
            for s in stories:
                if str(s["id"]) in url:
                    return make_story_resp(s)
            return make_story_resp({"type": "story", "id": 0})

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "topstories", "hot_limit": 10})

    # KeywordFilter.should_keep only rejects negative keywords;
    # all 3 stories pass since none match negative keywords
    assert len(results) == 3
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "hn"
    assert results[0].source_id == "hn_1001"
    assert results[0].community == "topstories"
    assert results[0].language == "en"


@pytest.mark.anyio
async def test_collect_negative_keyword_filter():
    """Stories matching negative keywords should be excluded."""
    collector = HNCollector(keyword_filter=_kf())

    stories = [
        _make_story(1001, "We're hiring senior engineers - job posting", kids=[]),
    ]

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = [1001]
    mock_ids_resp.raise_for_status = MagicMock()

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "topstories" in url:
                return mock_ids_resp
            resp = MagicMock()
            resp.json.return_value = stories[0]
            resp.raise_for_status = MagicMock()
            return resp

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "topstories"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_empty_story_ids():
    """No story IDs should return empty list."""
    collector = HNCollector(keyword_filter=_kf())

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = []
    mock_ids_resp.raise_for_status = MagicMock()

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_ids_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "topstories"})

    assert results == []


@pytest.mark.anyio
async def test_collect_skips_non_story_items():
    """Non-story items (polls, comments) should be skipped."""
    collector = HNCollector(keyword_filter=_kf())

    non_story = {"id": 1001, "type": "poll", "title": "Frustrated poll"}

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = [1001]
    mock_ids_resp.raise_for_status = MagicMock()

    mock_item_resp = MagicMock()
    mock_item_resp.json.return_value = non_story
    mock_item_resp.raise_for_status = MagicMock()

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "topstories" in url:
                return mock_ids_resp
            return mock_item_resp

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "topstories"})

    assert results == []


# ── Post field tests ─────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_post_fields():
    """Verify all CollectedPost fields are set correctly."""
    collector = HNCollector(keyword_filter=_kf())

    story = _make_story(
        story_id=42,
        title="I struggle with deployment tools",
        text="Ask HN: looking for alternatives",
        url="",
        score=200,
        descendants=15,
        by="user42",
        time_val=1705307400.0,
        kids=[],
    )

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = [42]
    mock_ids_resp.raise_for_status = MagicMock()

    mock_item_resp = MagicMock()
    mock_item_resp.json.return_value = story
    mock_item_resp.raise_for_status = MagicMock()

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "askstories" in url:
                return mock_ids_resp
            return mock_item_resp

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "askstories", "hot_limit": 5})

    assert len(results) == 1
    post = results[0]
    assert post.source_id == "hn_42"
    assert post.score == 200
    assert post.num_comments == 15
    assert post.author == "user42"
    assert post.content == "Ask HN: looking for alternatives"
    # No external URL → fallback to HN item URL
    assert "news.ycombinator.com" in post.url
    assert post.posted_at == 1705307400.0
    assert post.top_comments == []


@pytest.mark.anyio
async def test_collect_default_limit():
    """Default hot_limit should be 50."""
    collector = HNCollector(keyword_filter=_kf())

    with patch.object(collector, "_fetch_story_ids", new_callable=AsyncMock, return_value=[]) as spy:
        with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
            mock_client = AsyncMock()
            mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

            await collector.collect({"identifier": "topstories"})

    # Verify limit=50 was passed (default)
    assert spy.call_args.args[2] == 50


# ── Firebase quality filters ─────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_firebase_min_score_filter():
    """Stories below min_score should be skipped."""
    collector = HNCollector(keyword_filter=_kf())

    stories = [
        _make_story(1001, "I'm frustrated with tools", score=10, kids=[]),
        _make_story(1002, "I struggle with CI/CD", score=2, kids=[]),  # below threshold
    ]

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = [1001, 1002]
    mock_ids_resp.raise_for_status = MagicMock()

    def make_story_resp(story):
        resp = MagicMock()
        resp.json.return_value = story
        resp.raise_for_status = MagicMock()
        return resp

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "askstories" in url:
                return mock_ids_resp
            for s in stories:
                if str(s["id"]) in url:
                    return make_story_resp(s)
            return make_story_resp({"type": "story", "id": 0})

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "askstories",
            "hot_limit": 10,
            "min_score": 5,
        })

    assert len(results) == 1
    assert results[0].source_id == "hn_1001"


@pytest.mark.anyio
async def test_collect_firebase_max_age_filter():
    """Stories older than max_age_hours should be skipped."""
    collector = HNCollector(keyword_filter=_kf())
    now = time.time()

    stories = [
        _make_story(1001, "I'm frustrated with tools", time_val=now - 3600, kids=[]),  # 1h old
        _make_story(1002, "Pain point in deployment", time_val=now - 100000, kids=[]),  # ~28h old
    ]

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = [1001, 1002]
    mock_ids_resp.raise_for_status = MagicMock()

    def make_story_resp(story):
        resp = MagicMock()
        resp.json.return_value = story
        resp.raise_for_status = MagicMock()
        return resp

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "askstories" in url:
                return mock_ids_resp
            for s in stories:
                if str(s["id"]) in url:
                    return make_story_resp(s)
            return make_story_resp({"type": "story", "id": 0})

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "askstories",
            "hot_limit": 10,
            "max_age_hours": 24,
        })

    assert len(results) == 1
    assert results[0].source_id == "hn_1001"


@pytest.mark.anyio
async def test_collect_firebase_filters_before_comments():
    """Quality filters should run before fetching comments to save HTTP calls."""
    collector = HNCollector(keyword_filter=_kf())

    # Story that passes keyword but fails min_score
    low_score_story = _make_story(
        1001, "I'm frustrated with tools", score=1, kids=[2001, 2002]
    )

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = [1001]
    mock_ids_resp.raise_for_status = MagicMock()

    def make_story_resp(story):
        resp = MagicMock()
        resp.json.return_value = story
        resp.raise_for_status = MagicMock()
        return resp

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        fetch_comment_calls = []

        async def mock_get(url, **kwargs):
            if "askstories" in url:
                return mock_ids_resp
            if "/item/1001" in url:
                return make_story_resp(low_score_story)
            # Track comment fetch attempts
            fetch_comment_calls.append(url)
            return make_story_resp(_make_comment())

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "askstories",
            "hot_limit": 10,
            "min_score": 10,
        })

    assert len(results) == 0
    # No comment fetches should have occurred
    assert len(fetch_comment_calls) == 0


# ── Routing ───────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_routing_firebase():
    """Non-search identifiers should route to Firebase mode."""
    collector = HNCollector(keyword_filter=_kf())

    with patch.object(collector, "_collect_firebase", new_callable=AsyncMock, return_value=[]) as fb_mock:
        with patch.object(collector, "_collect_algolia", new_callable=AsyncMock) as alg_mock:
            await collector.collect({"identifier": "askstories"})

    fb_mock.assert_called_once()
    alg_mock.assert_not_called()


@pytest.mark.anyio
async def test_collect_routing_algolia():
    """search: identifiers should route to Algolia mode."""
    collector = HNCollector(keyword_filter=_kf())

    with patch.object(collector, "_collect_firebase", new_callable=AsyncMock) as fb_mock:
        with patch.object(collector, "_collect_algolia", new_callable=AsyncMock, return_value=[]) as alg_mock:
            await collector.collect({"identifier": "search:pain_points"})

    fb_mock.assert_not_called()
    alg_mock.assert_called_once()


# ── Cross-source dedup ────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_cross_source_dedup_firebase():
    """Same story appearing in two Firebase sources should only be collected once."""
    collector = HNCollector(keyword_filter=_kf())

    story = _make_story(1001, "I'm frustrated with tools", kids=[])

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = [1001]
    mock_ids_resp.raise_for_status = MagicMock()

    mock_item_resp = MagicMock()
    mock_item_resp.json.return_value = story
    mock_item_resp.raise_for_status = MagicMock()

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "askstories" in url or "showstories" in url:
                return mock_ids_resp
            return mock_item_resp

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        # First call: story is new
        r1 = await collector.collect({"identifier": "askstories", "hot_limit": 10})
        # Second call: same story should be deduped
        r2 = await collector.collect({"identifier": "showstories", "hot_limit": 10})

    assert len(r1) == 1
    assert len(r2) == 0


@pytest.mark.anyio
async def test_cross_source_dedup_algolia_skips_firebase():
    """Algolia should skip stories already collected by Firebase."""
    collector = HNCollector(keyword_filter=_kf())

    # First: Firebase collects story 42
    fb_story = _make_story(42, "I'm frustrated with CI tools", kids=[])

    mock_ids_resp = MagicMock()
    mock_ids_resp.json.return_value = [42]
    mock_ids_resp.raise_for_status = MagicMock()

    mock_item_resp = MagicMock()
    mock_item_resp.json.return_value = fb_story
    mock_item_resp.raise_for_status = MagicMock()

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "askstories" in url:
                return mock_ids_resp
            return mock_item_resp

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        fb_results = await collector.collect({"identifier": "askstories", "hot_limit": 10})

    assert len(fb_results) == 1

    # Then: Algolia returns same story 42
    hit = _make_algolia_hit(object_id="42", title="Frustrated with CI tools")

    with patch.object(collector, "_algolia_search", new_callable=AsyncMock, return_value=[hit]):
        with patch.object(collector, "_fetch_item", new_callable=AsyncMock, return_value=None):
            alg_results = await collector.collect({
                "identifier": "search:test",
                "hot_limit": 10,
                "search_queries": ["frustrated"],
                "algolia_min_points": 1,
                "algolia_max_age_hours": 48,
            })

    # Story 42 should be deduped
    assert len(alg_results) == 0


# ── Algolia mode ──────────────────────────────────────────────────────────


def _make_algolia_hit(
    object_id: str = "1001",
    title: str = "I'm frustrated with testing tools",
    points: int = 20,
    num_comments: int = 5,
    author: str = "user1",
    created_at_i: int | None = None,
    url: str = "https://example.com",
    story_text: str = "",
) -> dict:
    return {
        "objectID": object_id,
        "title": title,
        "points": points,
        "num_comments": num_comments,
        "author": author,
        "created_at_i": created_at_i or int(time.time()) - 3600,
        "url": url,
        "story_text": story_text,
    }


@pytest.mark.anyio
async def test_collect_algolia_basic():
    """Algolia mode should search, convert hits, and fetch comments."""
    collector = HNCollector(keyword_filter=_kf())

    hit = _make_algolia_hit(object_id="42", title="Frustrated with CI/CD")
    firebase_story = _make_story(42, kids=[2001])
    comment = _make_comment(2001, "Same here!")

    with patch.object(collector, "_algolia_search", new_callable=AsyncMock, return_value=[hit]):
        with patch.object(collector, "_fetch_item", new_callable=AsyncMock, return_value=firebase_story):
            with patch.object(collector, "_fetch_comments", new_callable=AsyncMock, return_value=[
                {"author": "commenter", "body": "Same here!", "score": 0}
            ]):
                results = await collector.collect({
                    "identifier": "search:test",
                    "hot_limit": 10,
                    "search_queries": ["frustrated"],
                    "algolia_min_points": 3,
                    "algolia_max_age_hours": 24,
                    "comment_limit": 5,
                })

    assert len(results) == 1
    post = results[0]
    assert post.source_id == "hn_42"
    assert post.community == "search:test"
    assert post.title == "Frustrated with CI/CD"
    assert len(post.top_comments) == 1


@pytest.mark.anyio
async def test_collect_algolia_dedup():
    """Duplicate objectIDs across queries should be deduplicated."""
    collector = HNCollector(keyword_filter=_kf())

    hit_a = _make_algolia_hit(object_id="100", title="Frustrated with X")
    hit_b = _make_algolia_hit(object_id="200", title="Pain point in Y")
    hit_dup = _make_algolia_hit(object_id="100", title="Frustrated with X")  # duplicate

    # _algolia_search returns different hits per query
    call_count = 0

    async def mock_search(client, query, min_points, cutoff_ts, hits_per_page):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return [hit_a, hit_b]
        else:
            return [hit_dup]  # duplicate of hit_a

    with patch.object(collector, "_algolia_search", side_effect=mock_search):
        with patch.object(collector, "_fetch_item", new_callable=AsyncMock, return_value=None):
            results = await collector.collect({
                "identifier": "search:test",
                "hot_limit": 50,
                "search_queries": ["frustrated", "pain point"],
                "algolia_min_points": 1,
                "algolia_max_age_hours": 48,
            })

    assert len(results) == 2
    ids = {r.source_id for r in results}
    assert ids == {"hn_100", "hn_200"}


@pytest.mark.anyio
async def test_collect_algolia_graceful_degradation():
    """Algolia failure should return empty list, not raise."""
    collector = HNCollector(keyword_filter=_kf())

    with patch("app.collectors.hn_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("Algolia down"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "search:test",
            "hot_limit": 10,
            "search_queries": ["frustrated"],
            "algolia_min_points": 3,
            "algolia_max_age_hours": 24,
        })

    assert results == []


# ── Algolia hit conversion ────────────────────────────────────────────────


def test_algolia_hit_to_story_dict():
    """Should map Algolia hit fields to Firebase-compatible format."""
    hit = _make_algolia_hit(
        object_id="12345",
        title="Test story",
        points=42,
        num_comments=10,
        author="testuser",
        created_at_i=1705307400,
        url="https://example.com/test",
        story_text="Some body text",
    )

    story = HNCollector._algolia_hit_to_story_dict(hit)

    assert story["id"] == 12345
    assert story["type"] == "story"
    assert story["title"] == "Test story"
    assert story["text"] == "Some body text"
    assert story["url"] == "https://example.com/test"
    assert story["score"] == 42
    assert story["descendants"] == 10
    assert story["by"] == "testuser"
    assert story["time"] == 1705307400
    assert story["kids"] == []


def test_algolia_hit_to_story_dict_no_url():
    """Ask HN posts have no URL — should default to empty string."""
    hit = _make_algolia_hit(url="", story_text="Ask HN: best tools?")

    story = HNCollector._algolia_hit_to_story_dict(hit)

    assert story["url"] == ""
    assert story["text"] == "Ask HN: best tools?"
