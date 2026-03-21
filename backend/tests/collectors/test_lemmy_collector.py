from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.lemmy_collector import LemmyCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["python", "automation", "tool"],
        negative=["hiring", "nsfw"],
    )


def _make_api_response(posts: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"posts": posts}
    resp.raise_for_status = MagicMock()
    return resp


def _make_comment_response(comments: list[dict] | None = None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"comments": comments or []}
    resp.raise_for_status = MagicMock()
    return resp


def _make_post_item(
    post_id: int = 1,
    name: str = "Test Post",
    body: str = "Test body content",
    score: int = 10,
    comments: int = 3,
    community_name: str = "technology",
    creator_name: str = "testuser",
    published: str = "2026-03-05T12:00:00Z",
    featured_community: bool = False,
    featured_local: bool = False,
) -> dict:
    return {
        "post": {
            "id": post_id,
            "name": name,
            "body": body,
            "ap_id": f"https://lemmy.world/post/{post_id}",
            "url": "",
            "published": published,
            "featured_community": featured_community,
            "featured_local": featured_local,
        },
        "counts": {
            "score": score,
            "comments": comments,
            "upvotes": score + 2,
            "downvotes": 2,
        },
        "community": {
            "name": community_name,
        },
        "creator": {
            "name": creator_name,
        },
    }


def _make_comment_item(
    comment_id: int = 1,
    content: str = "Great post!",
    score: int = 5,
    creator_name: str = "commenter",
    deleted: bool = False,
    removed: bool = False,
) -> dict:
    return {
        "comment": {
            "id": comment_id,
            "content": content,
            "deleted": deleted,
            "removed": removed,
        },
        "counts": {"score": score},
        "creator": {"name": creator_name},
    }


def _patch_client(post_response, comment_response=None):
    """Helper to patch httpx.AsyncClient with post list + optional comment responses."""
    mock_cls = patch("app.collectors.lemmy_collector.httpx.AsyncClient")

    def setup(mock):
        mock_client = AsyncMock()

        if comment_response is not None:
            # First call = post list, subsequent calls = comments
            mock_client.get = AsyncMock(side_effect=[post_response, comment_response])
        else:
            mock_client.get = AsyncMock(return_value=post_response)

        mock.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock.return_value.__aexit__ = AsyncMock(return_value=False)
        return mock

    return mock_cls, setup


# ── Basic collection ──────────────────────────────────────────────────


@pytest.mark.anyio
async def test_collect_community_basic():
    """Should parse Lemmy API posts and return CollectedPosts."""
    collector = LemmyCollector(keyword_filter=_kf())

    posts = [
        _make_post_item(
            post_id=1,
            name="Best Python automation tool",
            body="This tool is amazing for automation",
            score=25,
            comments=7,
        ),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        # post list + comment fetch (score=25, comments=7 >= threshold=5)
        mock_client.get = AsyncMock(side_effect=[
            _make_api_response(posts),
            _make_comment_response(),
        ])
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:technology",
            "hot_limit": 10,
            "max_age_hours": 0,  # disable for test
        })

    assert len(results) == 1
    assert isinstance(results[0], CollectedPost)
    assert results[0].source == "lemmy"
    assert results[0].source_id == "lemmy_1"
    assert results[0].score == 25
    assert results[0].num_comments == 7


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for Lemmy posts."""
    collector = LemmyCollector(keyword_filter=_kf())

    posts = [
        _make_post_item(
            post_id=42,
            name="New Python tool released",
            body="Check out this automation tool",
            score=50,
            comments=12,
            community_name="python",
            creator_name="pydev",
        ),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=[
            _make_api_response(posts),
            _make_comment_response([
                _make_comment_item(content="Looks useful!", score=8, creator_name="user1"),
            ]),
        ])
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:python",
            "max_age_hours": 0,
        })

    post = results[0]
    assert post.author == "pydev"
    assert post.community == "lemmy/python"
    assert post.url == "https://lemmy.world/post/42"
    assert post.metadata_extra["instance"] == "https://lemmy.world"
    assert post.metadata_extra["upvotes"] == 52
    assert post.metadata_extra["downvotes"] == 2
    # Comments fetched (12 >= threshold 5)
    assert len(post.top_comments) == 1
    assert post.top_comments[0]["body"] == "Looks useful!"
    assert post.top_comments[0]["score"] == 8


@pytest.mark.anyio
async def test_collect_search_identifier():
    """Should handle search:xxx identifier format."""
    collector = LemmyCollector(keyword_filter=_kf())

    posts = [
        _make_post_item(name="Python automation scripts", body="Great tool collection"),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(posts))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "search:python automation",
            "max_age_hours": 0,
        })

    assert len(results) == 1


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Posts matching negative keywords should be excluded."""
    collector = LemmyCollector(keyword_filter=_kf())

    posts = [
        _make_post_item(name="Hiring Python developer", body="We are hiring nsfw"),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(posts))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:technology",
            "max_age_hours": 0,
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = LemmyCollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "unknown:test"})
    assert results == []


# ── Filtering tests ───────────────────────────────────────────────────


@pytest.mark.anyio
async def test_filter_featured_posts():
    """Pinned/featured posts should be filtered out by default."""
    collector = LemmyCollector()

    posts = [
        _make_post_item(post_id=1, name="Welcome to our community", featured_community=True, score=500, comments=200),
        _make_post_item(post_id=2, name="Site-wide pinned post", featured_local=True, score=300),
        _make_post_item(post_id=3, name="Normal post about automation", score=20, comments=2),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(posts))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:selfhosted",
            "max_age_hours": 0,
        })

    assert len(results) == 1
    assert results[0].source_id == "lemmy_3"


@pytest.mark.anyio
async def test_filter_skip_featured_disabled():
    """skip_featured=False should keep pinned posts."""
    collector = LemmyCollector()

    posts = [
        _make_post_item(post_id=1, name="Pinned post", featured_community=True, score=100),
        _make_post_item(post_id=2, name="Normal post", score=20),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(posts))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:technology",
            "skip_featured": False,
            "max_age_hours": 0,
        })

    assert len(results) == 2


@pytest.mark.anyio
async def test_filter_max_age():
    """Posts older than max_age_hours should be filtered."""
    collector = LemmyCollector()

    posts = [
        _make_post_item(post_id=1, name="Recent post", published="2026-03-05T10:00:00Z"),
        _make_post_item(post_id=2, name="Old post", published="2020-01-01T00:00:00Z"),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(posts))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:selfhosted",
            "max_age_hours": 48,
        })

    # Only the recent post should survive
    assert len(results) <= 1
    if results:
        assert results[0].source_id == "lemmy_1"


@pytest.mark.anyio
async def test_filter_min_score():
    """Posts below min_score should be filtered."""
    collector = LemmyCollector()

    posts = [
        _make_post_item(post_id=1, name="Popular post", score=50),
        _make_post_item(post_id=2, name="Low score post", score=2),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(posts))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:technology",
            "min_score": 10,
            "max_age_hours": 0,
        })

    assert len(results) == 1
    assert results[0].score == 50


# ── Comment fetching tests ────────────────────────────────────────────


@pytest.mark.anyio
async def test_comments_fetched_for_high_engagement():
    """Comments should be fetched for posts with comments >= comment_threshold."""
    collector = LemmyCollector()

    posts = [
        _make_post_item(post_id=1, name="Hot discussion", score=30, comments=10),
    ]
    comment_items = [
        _make_comment_item(comment_id=1, content="Interesting!", score=5, creator_name="alice"),
        _make_comment_item(comment_id=2, content="Agreed", score=3, creator_name="bob"),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=[
            _make_api_response(posts),
            _make_comment_response(comment_items),
        ])
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:technology",
            "comment_threshold": 5,
            "max_age_hours": 0,
        })

    assert len(results) == 1
    assert len(results[0].top_comments) == 2
    assert results[0].top_comments[0]["author"] == "alice"
    assert results[0].top_comments[0]["body"] == "Interesting!"
    assert results[0].top_comments[0]["score"] == 5


@pytest.mark.anyio
async def test_comments_skipped_for_low_engagement():
    """Comments should NOT be fetched for posts below comment_threshold."""
    collector = LemmyCollector()

    posts = [
        _make_post_item(post_id=1, name="Quiet post", score=15, comments=2),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(posts))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:technology",
            "comment_threshold": 5,
            "max_age_hours": 0,
        })

    assert len(results) == 1
    assert results[0].top_comments == []
    # Only 1 API call (post list), no comment fetch
    assert mock_client.get.call_count == 1


@pytest.mark.anyio
async def test_deleted_comments_excluded():
    """Deleted/removed comments should not be included."""
    collector = LemmyCollector()

    posts = [
        _make_post_item(post_id=1, name="Discussion", score=20, comments=8),
    ]
    comment_items = [
        _make_comment_item(comment_id=1, content="Good point", score=5),
        _make_comment_item(comment_id=2, content="[deleted]", deleted=True),
        _make_comment_item(comment_id=3, content="[removed]", removed=True),
    ]

    with patch("app.collectors.lemmy_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=[
            _make_api_response(posts),
            _make_comment_response(comment_items),
        ])
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "community:technology",
            "comment_threshold": 5,
            "max_age_hours": 0,
        })

    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["body"] == "Good point"
