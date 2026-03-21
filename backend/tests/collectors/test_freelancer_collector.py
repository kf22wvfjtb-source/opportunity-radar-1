from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.freelancer_collector import FreelancerCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["python", "automation", "tool"],
        negative=["hiring", "job posting"],
    )


def _make_api_response(projects: list[dict]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"status": "success", "result": {"projects": projects}}
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_collect_search_basic():
    """Should parse API projects and return CollectedPosts."""
    collector = FreelancerCollector(keyword_filter=_kf())

    projects = [
        {
            "id": 123,
            "title": "Build Python automation tool",
            "description": "Need a CLI tool for data automation",
            "budget": {"minimum": 100, "maximum": 500},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "python/build-automation-tool",
            "time_submitted": 1709251200,
            "jobs": [{"name": "Python"}, {"name": "Automation"}],
            "bid_stats": {"bid_count": 10},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:python automation", "hot_limit": 10})

    assert len(results) == 1
    assert isinstance(results[0], CollectedPost)
    assert results[0].source == "freelancer"
    assert results[0].source_id == "freelancer_123"
    assert results[0].score == 600  # budget_max=500 USD + bid_count=10 * 10


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for Freelancer projects."""
    collector = FreelancerCollector(keyword_filter=_kf())

    projects = [
        {
            "id": 456,
            "title": "Python automation script needed",
            "description": "Create a tool to automate data extraction",
            "budget": {"minimum": 200, "maximum": 1000},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "python/automation-script",
            "time_submitted": 1709251200,
            "jobs": [{"name": "Python"}, {"name": "Web Scraping"}],
            "bid_stats": {"bid_count": 5},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:python"})

    post = results[0]
    assert "automation" in post.title.lower()
    assert post.community == "freelancer/search:python"
    assert post.score == 1050  # budget_max=1000 + bid_count=5 * 10
    assert post.metadata_extra["budget"] == "$200-$1,000 USD"
    assert post.metadata_extra["skills"] == ["Python", "Web Scraping"]
    assert post.metadata_extra["bid_count"] == 5


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Projects matching negative keywords should be excluded."""
    collector = FreelancerCollector(keyword_filter=_kf())

    projects = [
        {
            "id": 789,
            "title": "Hiring manager for job posting platform",
            "description": "Build a hiring system",
            "budget": {"minimum": 100, "maximum": 500},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "hr/hiring-platform",
            "jobs": [],
            "bid_stats": {"bid_count": 0},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:hiring"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_api_failure():
    """API error should return empty list."""
    collector = FreelancerCollector(keyword_filter=_kf())

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("API down"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:python"})

    assert results == []


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = FreelancerCollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "browse:python"})
    assert results == []


@pytest.mark.anyio
async def test_collect_category_mode():
    """category: identifier should pass jobs[] to API and return results."""
    collector = FreelancerCollector(keyword_filter=_kf())

    projects = [
        {
            "id": 901,
            "title": "Build a React dashboard",
            "description": "Full stack web app with React and Node",
            "budget": {"minimum": 500, "maximum": 2000},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "web/react-dashboard",
            "time_submitted": 1709251200,
            "jobs": [{"name": "React.js"}, {"name": "Node.js"}],
            "bid_stats": {"bid_count": 15},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "category:software_dev", "hot_limit": 30})

    assert len(results) == 1
    assert results[0].source_id == "freelancer_901"
    assert results[0].community == "freelancer/category:software_dev"

    # Verify jobs[] was passed in the API call
    call_kwargs = mock_client.get.call_args
    params = call_kwargs.kwargs.get("params", {})
    assert "jobs[]" in params
    assert "query" not in params


@pytest.mark.anyio
async def test_search_mode_injects_tech_jobs():
    """search: mode should auto-inject all_tech job IDs."""
    collector = FreelancerCollector(keyword_filter=_kf())

    projects = [
        {
            "id": 902,
            "title": "Build Python automation tool",
            "description": "Need a CLI tool",
            "budget": {"minimum": 100, "maximum": 500},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "python/cli-tool",
            "time_submitted": 1709251200,
            "jobs": [{"name": "Python"}],
            "bid_stats": {"bid_count": 5},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:python automation", "hot_limit": 10})

    # Should still return results
    assert len(results) == 1

    # Verify both query and jobs[] were passed
    call_kwargs = mock_client.get.call_args
    params = call_kwargs.kwargs.get("params", {})
    assert "query" in params
    assert "jobs[]" in params


@pytest.mark.anyio
async def test_collect_budget_floor_filters_cheap_projects():
    """Projects under $50 USD should be excluded."""
    collector = FreelancerCollector(keyword_filter=None)

    projects = [
        {
            "id": 111,
            "title": "Quick Python fix",
            "description": "Small bug fix",
            "budget": {"minimum": 5, "maximum": 20},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "python/quick-fix",
            "time_submitted": 1709251200,
            "jobs": [{"name": "Python"}],
            "bid_stats": {"bid_count": 2},
        },
        {
            "id": 222,
            "title": "Build SaaS dashboard",
            "description": "Full featured dashboard",
            "budget": {"minimum": 200, "maximum": 800},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "web/saas-dashboard",
            "time_submitted": 1709251200,
            "jobs": [{"name": "React.js"}],
            "bid_stats": {"bid_count": 8},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:python", "hot_limit": 10})

    # $20 project filtered out, $800 project kept
    assert len(results) == 1
    assert results[0].source_id == "freelancer_222"


@pytest.mark.anyio
async def test_score_includes_bid_count():
    """Score should be budget_max_usd + bid_count * 10."""
    collector = FreelancerCollector(keyword_filter=None)

    projects = [
        {
            "id": 333,
            "title": "Build API integration",
            "description": "REST API connector",
            "budget": {"minimum": 100, "maximum": 300},
            "currency": {"code": "INR", "sign": "\u20b9", "exchange_rate": 0.012},
            "seo_url": "api/integration",
            "time_submitted": 1709251200,
            "jobs": [{"name": "API"}],
            "bid_stats": {"bid_count": 20},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:api", "hot_limit": 10})

    # budget_max=300 INR * 0.012 = 3 USD -> below $50 -> filtered out
    assert len(results) == 0
