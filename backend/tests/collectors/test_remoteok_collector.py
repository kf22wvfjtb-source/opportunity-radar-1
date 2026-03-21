import json
from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.remoteok_collector import RemoteOKCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["python", "automation", "tool"],
        negative=["hiring", "job posting"],
    )


def _make_jobs_html(jobs: list[dict]) -> str:
    """Build minimal HTML with JSON-LD JobPosting blocks."""
    parts = ["<html><head>"]
    for job in jobs:
        ld = {
            "@context": "http://schema.org",
            "@type": "JobPosting",
            "title": job.get("title", ""),
            "description": job.get("description", ""),
            "datePosted": job.get("datePosted", "2026-03-01T00:00:00+00:00"),
            "hiringOrganization": {
                "@type": "Organization",
                "name": job.get("company", ""),
            },
        }
        if job.get("salary_min") or job.get("salary_max"):
            ld["baseSalary"] = {
                "@type": "MonetaryAmount",
                "currency": "USD",
                "value": {
                    "@type": "QuantitativeValue",
                    "minValue": job.get("salary_min", 0),
                    "maxValue": job.get("salary_max", 0),
                    "unitText": "YEAR",
                },
            }
        parts.append(f'<script type="application/ld+json">{json.dumps(ld)}</script>')
    parts.append("</head><body></body></html>")
    return "\n".join(parts)


@pytest.mark.anyio
async def test_collect_search_basic():
    """Should parse JSON-LD jobs and return CollectedPosts."""
    collector = RemoteOKCollector(keyword_filter=_kf())

    html = _make_jobs_html([
        {
            "title": "Python Automation Engineer",
            "description": "Build automation tools for data pipelines",
            "company": "Acme Corp",
            "salary_min": 80000,
            "salary_max": 120000,
        },
        {
            "title": "Python Developer",
            "description": "Create web scraping tool",
            "company": "Tech Inc",
        },
    ])

    with patch("app.collectors.remoteok_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "search:python", "hot_limit": 10})

    assert len(results) == 2
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "remoteok"
    assert results[0].source_id.startswith("remoteok_")
    assert results[0].community == "remoteok/search:python"


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for RemoteOK jobs."""
    collector = RemoteOKCollector(keyword_filter=_kf())

    html = _make_jobs_html([
        {
            "title": "Senior Python Automation Lead",
            "description": "Build automation tool for CI/CD",
            "company": "DevOps Inc",
            "salary_min": 100000,
            "salary_max": 150000,
        },
    ])

    with patch("app.collectors.remoteok_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "search:python"})

    assert len(results) == 1
    post = results[0]
    assert "DevOps Inc" in post.title
    assert "CI/CD" in post.content
    assert post.score == 150000
    assert post.metadata_extra["salary_min"] == 100000
    assert post.metadata_extra["company"] == "DevOps Inc"
    assert post.author == "DevOps Inc"


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Jobs matching negative keywords should be excluded."""
    collector = RemoteOKCollector(keyword_filter=_kf())

    html = _make_jobs_html([
        {
            "title": "Hiring Manager for Job Posting Platform",
            "description": "Build a hiring and job posting system",
            "company": "HR Corp",
        },
    ])

    with patch("app.collectors.remoteok_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "search:hiring"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_fetch_failure():
    """Failed page fetch should return empty list."""
    collector = RemoteOKCollector(keyword_filter=_kf())

    with patch("app.collectors.remoteok_collector.fetch_page", new_callable=AsyncMock, return_value=None):
        results = await collector.collect({"identifier": "search:python"})

    assert results == []


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = RemoteOKCollector(keyword_filter=_kf())

    results = await collector.collect({"identifier": "browse:python"})
    assert results == []


@pytest.mark.anyio
async def test_collect_empty_results():
    """HTML without JSON-LD JobPostings should return empty list."""
    collector = RemoteOKCollector(keyword_filter=_kf())

    with patch("app.collectors.remoteok_collector.fetch_page", new_callable=AsyncMock, return_value="<html><body></body></html>"):
        results = await collector.collect({"identifier": "search:python"})

    assert results == []
