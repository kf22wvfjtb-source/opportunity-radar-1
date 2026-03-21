import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.stackoverflow_collector import StackOverflowCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["frustrated", "pain point", "is there a tool"],
        negative=["hiring", "job posting"],
    )


def _make_question(
    question_id=100001,
    title="Is there a tool to automate database migrations?",
    body="I'm frustrated with manual migrations...",
    score=45,
    view_count=12000,
    answer_count=2,
    is_answered=False,
    accepted_answer_id=None,
    bounty_amount=0,
    tags=None,
    creation_date=1709280000,
    link="https://stackoverflow.com/questions/100001",
    owner=None,
) -> dict:
    return {
        "question_id": question_id,
        "title": title,
        "body": body,
        "score": score,
        "view_count": view_count,
        "answer_count": answer_count,
        "is_answered": is_answered,
        "accepted_answer_id": accepted_answer_id,
        "bounty_amount": bounty_amount,
        "tags": tags or ["python", "database"],
        "creation_date": creation_date,
        "last_activity_date": creation_date + 86400,
        "link": link,
        "owner": owner or {"display_name": "devuser", "user_id": 12345},
    }


def _make_answer(answer_id=200001, body="You can try this workaround...", score=15, is_accepted=False, question_id=100001):
    return {
        "answer_id": answer_id,
        "question_id": question_id,
        "body": body,
        "score": score,
        "is_accepted": is_accepted,
        "owner": {"display_name": "answerer"},
    }


def _mock_resp(items, has_more=False, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = {"items": items, "has_more": has_more}
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_collect_unresolved():
    """Collect unresolved questions (no upvoted/accepted answer, recent)."""
    q = _make_question(is_answered=False, answer_count=1, view_count=5000)
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/answers" in url:
                return _mock_resp([])
            # Verify it hits /questions/unanswered endpoint
            assert "/unanswered" in url or "/answers" in url
            return _mock_resp([q])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "unresolved",
            "site": "stackoverflow",
            "hot_limit": 50,
            "days": 90,
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "stackoverflow"
    assert post.source_id == "so_100001"
    assert post.community == "python,database"
    assert post.language == "en"
    assert post.metadata_extra["view_count"] == 5000
    assert post.metadata_extra["is_answered"] is False


@pytest.mark.anyio
async def test_collect_bounty():
    """Collect featured/bounty questions."""
    q = _make_question(bounty_amount=500)
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/featured" in url:
                return _mock_resp([q])
            if "/answers" in url:
                return _mock_resp([_make_answer(is_accepted=False)])
            return _mock_resp([q])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "bounty",
            "site": "stackoverflow",
            "hot_limit": 50,
        })

    assert len(results) == 1
    assert results[0].metadata_extra["bounty_amount"] == 500


@pytest.mark.anyio
async def test_collect_tool_search():
    """tool_search uses /search/advanced with expanded queries."""
    q = _make_question(title="Is there an alternative to webpack?")
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        search_call_count = 0

        async def mock_get(url, **kwargs):
            nonlocal search_call_count
            if "/search/advanced" in url:
                search_call_count += 1
                # Only first query returns results
                if search_call_count == 1:
                    return _mock_resp([q])
                return _mock_resp([])
            if "/answers" in url:
                return _mock_resp([])
            return _mock_resp([])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "tool_search",
            "site": "stackoverflow",
            "hot_limit": 50,
            "days": 365,
        })

    assert len(results) == 1
    assert results[0].title == "Is there an alternative to webpack?"
    # Should have made multiple search calls (one per query)
    assert search_call_count > 1


@pytest.mark.anyio
async def test_answers_as_top_comments():
    """Top answers are mapped to top_comments with is_accepted flag."""
    q = _make_question(answer_count=2)
    answers = [
        _make_answer(answer_id=1, score=30, is_accepted=True, body="Accepted answer"),
        _make_answer(answer_id=2, score=10, is_accepted=False, body="Alternative"),
    ]
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/answers" in url:
                return _mock_resp(answers)
            return _mock_resp([q])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "unresolved",
            "site": "stackoverflow",
            "hot_limit": 50,
        })

    assert len(results) == 1
    comments = results[0].top_comments
    assert len(comments) == 2
    assert comments[0]["score"] == 30  # sorted by score desc


@pytest.mark.anyio
async def test_negative_score_filtered():
    """Questions with negative score are excluded."""
    q = _make_question(score=-3, title="Bad question about database stuff")
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_resp([q]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "votes",
            "site": "stackoverflow",
            "hot_limit": 50,
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_http_error_returns_empty():
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("API down"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "unresolved", "site": "stackoverflow", "hot_limit": 50
        })

    assert results == []


@pytest.mark.anyio
async def test_tool_search_deduplicates_across_queries():
    """Same question returned by multiple queries should only appear once."""
    q = _make_question(question_id=999)
    collector = StackOverflowCollector(api_key="test-key", keyword_filter=_kf())

    with patch("app.collectors.stackoverflow_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()

        async def mock_get(url, **kwargs):
            if "/search/advanced" in url:
                return _mock_resp([q])  # every query returns same question
            if "/answers" in url:
                return _mock_resp([])
            return _mock_resp([])

        mock_client.get = mock_get
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "tool_search",
            "site": "stackoverflow",
            "hot_limit": 50,
        })

    assert len(results) == 1
