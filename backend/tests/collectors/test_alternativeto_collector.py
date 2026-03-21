import json
from unittest.mock import AsyncMock, patch

import pytest

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.alternativeto_collector import AlternativeToCollector


def _kf() -> KeywordFilter:
    return KeywordFilter(
        positive=["project", "management", "task", "tool"],
        negative=["hiring", "job posting"],
    )


def _make_alternatives_html(alternatives: list[dict], comments: list[dict] | None = None) -> str:
    """Build minimal HTML matching AlternativeTo parsing patterns."""
    # JSON-LD ItemList
    item_list = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": i + 1,
                "url": f"https://alternativeto.net/software/{alt['slug']}/about/",
                "name": alt["name"],
            }
            for i, alt in enumerate(alternatives)
        ],
    }

    parts = [
        "<html><head>",
        f'<script type="application/ld+json">{json.dumps(item_list)}</script>',
        "</head><body>",
    ]

    # App item blocks
    for alt in alternatives:
        desc = alt.get("description", "A great tool for teams")
        parts.append(f'''
        <div class="app-item-container">
            <a href="/software/{alt['slug']}/about/">{alt['name']}</a>
            <span>{desc}</span>
        </div>
        ''')

    # Comments
    if comments:
        parts.append('<div class="md_Comments">')
        for c in comments:
            sentiment = c.get("sentiment", "Positive")
            parts.append(f'<div class="group/comment">{c.get("author", "User")}{sentiment} comment{c.get("text", "")}</div>')
        parts.append("</div>")

    parts.append("</body></html>")
    return "\n".join(parts)


@pytest.mark.anyio
async def test_collect_basic():
    """Should parse alternatives and return CollectedPosts."""
    collector = AlternativeToCollector(keyword_filter=_kf())

    html = _make_alternatives_html([
        {"name": "Trello", "slug": "trello", "description": "Organize tasks with boards and cards for project management"},
        {"name": "Jira", "slug": "jira", "description": "Project management tool for agile teams"},
    ])

    with patch("app.collectors.alternativeto_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "software/asana", "hot_limit": 10})

    assert len(results) == 2
    assert all(isinstance(r, CollectedPost) for r in results)
    assert results[0].source == "alternativeto"
    assert results[0].source_id.startswith("altto_")
    assert "asana" in results[0].community


@pytest.mark.anyio
async def test_collect_field_mapping():
    """Verify field mapping for AlternativeTo listings."""
    collector = AlternativeToCollector(keyword_filter=_kf())

    html = _make_alternatives_html([
        {"name": "ClickUp", "slug": "clickup", "description": "All-in-one project management and task tracking tool"},
    ])

    with patch("app.collectors.alternativeto_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "software/asana"})

    post = results[0]
    assert "ClickUp" in post.title
    assert "asana" in post.title.lower()
    assert post.metadata_extra["alternative_to"] == "asana"
    assert post.metadata_extra["alternative_name"] == "ClickUp"


@pytest.mark.anyio
async def test_collect_negative_filter():
    """Listings matching negative keywords should be excluded."""
    collector = AlternativeToCollector(keyword_filter=_kf())

    html = _make_alternatives_html([
        {"name": "HiringTool", "slug": "hiringtool", "description": "Job posting and hiring platform"},
    ])

    with patch("app.collectors.alternativeto_collector.fetch_page", new_callable=AsyncMock, return_value=html):
        results = await collector.collect({"identifier": "software/asana"})

    assert len(results) == 0


@pytest.mark.anyio
async def test_collect_fetch_failure():
    """Failed page fetch should return empty list."""
    collector = AlternativeToCollector(keyword_filter=_kf())

    with patch("app.collectors.alternativeto_collector.fetch_page", new_callable=AsyncMock, return_value=None):
        results = await collector.collect({"identifier": "software/asana"})

    assert results == []


@pytest.mark.anyio
async def test_collect_unknown_identifier():
    """Unknown identifier should return empty list."""
    collector = AlternativeToCollector(keyword_filter=_kf())
    results = await collector.collect({"identifier": "category/test"})
    assert results == []
