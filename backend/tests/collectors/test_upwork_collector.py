from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.upwork_collector import UpworkCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["python", "automation", "tool"],
        negative=["hiring", "job posting"],
    )


def _make_jobs_html(jobs: list[dict]) -> str:
    """Build minimal HTML that matches Upwork job parsing patterns."""
    parts = []
    for i, job in enumerate(jobs):
        parts.append(f'<h2 class="job-title"><a href="/jobs/~{i:04d}">{job.get("title", "")}</a></h2>')
        parts.append(f'<p class="job-description">{job.get("description", "")}</p>')
        if job.get("budget"):
            parts.append(f'Budget: {job["budget"]}')
        for skill in job.get("skills", []):
            parts.append(f'<span class="skill">{skill}</span>')
    return "\n".join(parts)


@pytest.mark.anyio
async def test_collect_search_basic():
    """Should parse search results and return CollectedPosts."""
    collector = UpworkCollector(keyword_filter=_kf())

    html = _make_jobs_html([
        {"title": "Build Python automation tool", "description": "Need a CLI tool", "budget": "$500", "skills": ["Python", "CLI"]},
        {"title": "Create web scraper", "description": "Scrape data from sites", "budget": "$300", "skills": ["Python"]},
    ])

    with patch("app.collectors.upwork_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "search:python automation", "hot_limit": 10})

    assert len(results) == 2
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "upwork"
    assert results[0].source_id.startswith("upwork_")
    assert results[0].community == "upwork/search:python automation"


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for Upwork jobs."""
    collector = UpworkCollector(keyword_filter=_kf())

    html = _make_jobs_html([
        {"title": "Python automation developer needed", "description": "Build automation tool for data pipeline", "budget": "$1,000", "skills": ["Python", "Automation"]},
    ])

    with patch("app.collectors.upwork_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "search:python automation"})

    assert len(results) == 1
    post = results[0]
    assert "automation" in post.title.lower()
    assert "data pipeline" in post.content
    assert post.score == 1000  # $1,000 parsed as 1000
    assert post.metadata_extra["budget"] == "$1,000"


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Jobs matching negative keywords should be excluded."""
    collector = UpworkCollector(keyword_filter=_kf())

    html = _make_jobs_html([
        {"title": "Hiring manager for job posting system", "description": "Build a hiring platform"},
    ])

    with patch("app.collectors.upwork_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "search:hiring tool"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_fetch_failure():
    """Failed page fetch should return empty list."""
    collector = UpworkCollector(keyword_filter=_kf())

    with patch("app.collectors.upwork_collector.fetch_page", new_callable=AsyncMock, return_value=None):
        results = await collector.collect({"identifier": "search:python"})

    assert results == []


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = UpworkCollector(keyword_filter=_kf())

    results = await collector.collect({"identifier": "browse:python"})
    assert results == []


@pytest.mark.anyio
async def test_collect_empty_results():
    """Empty HTML (no jobs parsed) should return empty list."""
    collector = UpworkCollector(keyword_filter=_kf())

    with patch("app.collectors.upwork_collector.fetch_page", new_callable=AsyncMock, return_value="<html><body></body></html>"):
        results = await collector.collect({"identifier": "search:python"})

    assert results == []
