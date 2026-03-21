import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.github_collector import GitHubCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "wish there was", "pain point"],
        negative=["hiring", "job posting"],
    )


def _make_issue(
    node_id="I_abc123",
    number=42,
    title="Feature request: better debugging support",
    body="I wish there was a way to debug this more easily.",
    html_url="https://github.com/owner/repo/issues/42",
    url="https://api.github.com/repos/owner/repo/issues/42",
    created_at="2025-06-01T10:00:00Z",
    closed_at=None,
    user_login="reporter",
    comments=5,
    reactions_plus_one=25,
    reactions_eyes=10,
    labels=None,
    assignees=None,
    author_association="NONE",
) -> dict:
    return {
        "node_id": node_id,
        "number": number,
        "title": title,
        "body": body,
        "html_url": html_url,
        "url": url,
        "created_at": created_at,
        "closed_at": closed_at,
        "state": "closed" if closed_at else "open",
        "user": {"login": user_login},
        "comments": comments,
        "reactions": {
            "+1": reactions_plus_one,
            "-1": 0,
            "laugh": 0,
            "hooray": 0,
            "confused": 2,
            "heart": 1,
            "rocket": 3,
            "eyes": reactions_eyes,
        },
        "labels": labels or [{"name": "enhancement"}],
        "assignees": assignees or [],
        "author_association": author_association,
        "pull_request": None,  # Not a PR
    }


def _make_comment(body="Same issue here!", login="commenter", reactions_plus_one=3):
    return {
        "user": {"login": login},
        "body": body,
        "reactions": {"+1": reactions_plus_one},
    }


def _mock_resp(json_data, status_code=200, headers=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.raise_for_status = MagicMock()
    resp.headers = headers or {"X-RateLimit-Remaining": "4999"}
    return resp


def _mock_search_resp(items, total_count=None):
    return _mock_resp({
        "total_count": total_count or len(items),
        "incomplete_results": False,
        "items": items,
    })


@pytest.mark.anyio
async def test_search_mode_basic():
    """Search mode returns issues matching query."""
    issue = _make_issue()
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/search/issues" in url:
                return _mock_search_resp([issue])
            if "/comments" in url:
                return _mock_resp([_make_comment()])
            return _mock_resp({})

        mock_client.get = mock_get
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "label:enhancement is:issue is:open sort:reactions",
            "type": "search",
            "hot_limit": 50,
            "fetch_comments": True,
            "max_comments_per_issue": 10,
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "github"
    assert post.source_id == "gh_I_abc123"
    assert post.language == "en"
    assert post.score > 0  # composite score
    assert post.metadata_extra["reactions"]["+1"] == 25


@pytest.mark.anyio
async def test_repo_issues_mode():
    """Repo mode fetches issues from specific repo."""
    issue = _make_issue()
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/repos/owner/repo/issues" in url:
                return _mock_resp([issue])
            if url.rstrip("/").endswith("/repos/owner/repo"):
                return _mock_resp({"full_name": "owner/repo", "stargazers_count": 5000})
            if "/comments" in url:
                return _mock_resp([])
            return _mock_resp([])

        mock_client.get = mock_get
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "owner/repo",
            "type": "repo_issues",
            "hot_limit": 50,
        })

    assert len(results) == 1
    assert results[0].community == "owner/repo"


@pytest.mark.anyio
async def test_composite_score_calculation():
    """Score includes reactions, age, and demand density."""
    # Old issue (600+ days) with high reactions, no assignee
    issue = _make_issue(
        created_at="2024-06-01T00:00:00Z",
        reactions_plus_one=50,
        reactions_eyes=20,
        assignees=[],
    )
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/search/issues" in url:
                return _mock_search_resp([issue])
            if "/comments" in url:
                return _mock_resp([])
            return _mock_resp({})

        mock_client.get = mock_get
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test query",
            "type": "search",
            "hot_limit": 50,
        })

    assert len(results) == 1
    # 50 + 10 (eyes/2) = 60 base, * age_multiplier > 1, + abandoned_bonus 20
    assert results[0].score > 60


@pytest.mark.anyio
async def test_pull_requests_excluded():
    """Items with pull_request field are skipped."""
    issue = _make_issue()
    issue["pull_request"] = {"url": "https://api.github.com/repos/o/r/pulls/1"}
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_search_resp([issue]))
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test", "type": "search", "hot_limit": 50
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_me_too_comment_counting():
    """Comments like '+1', 'same here' are counted for scoring."""
    issue = _make_issue(reactions_plus_one=10)
    me_too_comments = [
        _make_comment(body="+1", login="u1"),
        _make_comment(body="Same here, this is needed", login="u2"),
        _make_comment(body="I have a detailed workaround involving three scripts...", login="u3"),
    ]
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/search/issues" in url:
                return _mock_search_resp([issue])
            if "/comments" in url:
                return _mock_resp(me_too_comments)
            return _mock_resp({})

        mock_client.get = mock_get
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test", "type": "search", "hot_limit": 50,
            "fetch_comments": True, "max_comments_per_issue": 20,
        })

    assert len(results) == 1
    # "+1" and "Same here" are me-too (short), the long one is not
    # Score should be higher than just reactions alone
    assert results[0].score > 10


@pytest.mark.anyio
async def test_http_error_returns_empty():
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("rate limited"))
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test", "type": "search", "hot_limit": 50
        })

    assert results == []


@pytest.mark.anyio
async def test_body_truncated_at_3000():
    """Body is truncated to 3000 chars, not 1500."""
    long_body = "I wish there was " + "x" * 5000
    issue = _make_issue(body=long_body)
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_search_resp([issue]))
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test", "type": "search", "hot_limit": 50,
            "fetch_comments": False, "min_reactions": 0,
        })

    assert len(results) == 1
    assert len(results[0].content) == 3000


@pytest.mark.anyio
async def test_retry_on_rate_limit():
    """Retries on 403/429 rate limit, then succeeds."""
    issue = _make_issue()
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    rate_limit_resp = MagicMock()
    rate_limit_resp.status_code = 429
    rate_limit_resp.headers = {"Retry-After": "0.1"}

    success_resp = _mock_search_resp([issue])

    call_count = 0

    async def mock_get(url, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1 and "/search/issues" in url:
            return rate_limit_resp
        if "/search/issues" in url:
            return success_resp
        return _mock_resp([])

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = mock_get
        mock_client.is_closed = False
        mock_client.aclose = AsyncMock()
        mock_cls.return_value = mock_client

        results = await collector.collect({
            "identifier": "test", "type": "search", "hot_limit": 50,
            "fetch_comments": False,
        })

    assert len(results) == 1
    assert call_count >= 2  # at least one retry
