"""End-to-end smoke test: hit real APIs with each collector, verify we get data back.

Run with:  .venv/bin/python -m pytest tests/e2e_collector_smoke_test.py -v -s

This test requires network access. Collectors that need API keys will be
skipped if the corresponding env var is not set.
"""

import asyncio
import os
import sys
import time

import pytest

from app.config import settings
from app.collectors.keyword_filter import KeywordFilter

# Permissive filter — we want data, not precision
PERMISSIVE_FILTER = KeywordFilter(positive=[], negative=[])


def _skip_if_no_key(key_name: str, key_value: str):
    if not key_value:
        pytest.skip(f"{key_name} not configured — skipping")


# ──────────────────────────────────────────────
# 1. Hacker News (no auth needed)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_hn_collector_live():
    from app.collectors.hn_collector import HNCollector

    collector = HNCollector(keyword_filter=PERMISSIVE_FILTER)
    results = await collector.collect({
        "identifier": "topstories",
        "hot_limit": 5,
    })
    print(f"\n  HN: {len(results)} posts collected")
    assert len(results) > 0, "HN should return at least 1 post"
    post = results[0]
    assert post.source == "hn"
    assert post.title
    assert post.url or post.content
    print(f"  Sample: {post.title[:80]}")


# ──────────────────────────────────────────────
# 2. Lobsters (no auth needed)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_lobsters_collector_live():
    from app.collectors.lobsters_collector import LobstersCollector

    collector = LobstersCollector(keyword_filter=PERMISSIVE_FILTER)
    results = await collector.collect({
        "identifier": "hottest",
        "hot_limit": 5,
        "pages": 1,
    })
    print(f"\n  Lobsters: {len(results)} posts collected")
    assert len(results) > 0, "Lobsters should return at least 1 post"
    post = results[0]
    assert post.source == "lobsters"
    assert post.title
    print(f"  Sample: {post.title[:80]}")


# ──────────────────────────────────────────────
# 3. Dev.to (no auth needed)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_devto_collector_live():
    from app.collectors.devto_collector import DevToCollector

    collector = DevToCollector(keyword_filter=PERMISSIVE_FILTER)
    results = await collector.collect({
        "identifier": "discuss_daily",
        "hot_limit": 5,
    })
    print(f"\n  Dev.to: {len(results)} posts collected")
    assert len(results) > 0, "Dev.to should return at least 1 post"
    post = results[0]
    assert post.source == "devto"
    assert post.title
    print(f"  Sample: {post.title[:80]}")


# ──────────────────────────────────────────────
# 4. Stack Overflow (optional key, works without)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_stackoverflow_collector_live():
    from app.collectors.stackoverflow_collector import StackOverflowCollector

    collector = StackOverflowCollector(
        api_key=settings.stackoverflow_api_key,
        keyword_filter=PERMISSIVE_FILTER,
    )
    results = await collector.collect({
        "identifier": "unanswered",
        "site": "stackoverflow",
        "tags": "python",
        "hot_limit": 5,
    })
    print(f"\n  Stack Overflow: {len(results)} questions collected")
    assert len(results) > 0, "SO should return at least 1 question"
    post = results[0]
    assert post.source == "stackoverflow"
    assert post.title
    assert post.metadata_extra is not None
    print(f"  Sample: {post.title[:80]} (views={post.metadata_extra.get('view_count', '?')})")


# ──────────────────────────────────────────────
# 5. GitHub (optional token, works without)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_github_collector_live():
    from app.collectors.github_collector import GitHubCollector

    collector = GitHubCollector(
        token=settings.github_token,
        keyword_filter=PERMISSIVE_FILTER,
    )
    results = await collector.collect({
        "identifier": "label:enhancement is:issue is:open sort:reactions-+1-desc",
        "type": "search",
        "hot_limit": 5,
    })
    print(f"\n  GitHub: {len(results)} issues collected")
    assert len(results) > 0, "GitHub should return at least 1 issue"
    post = results[0]
    assert post.source == "github"
    assert post.title
    assert post.metadata_extra is not None
    print(f"  Sample: {post.title[:80]} (score={post.score})")


# ──────────────────────────────────────────────
# 6. V2EX (optional token)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_v2ex_collector_live():
    from app.collectors.v2ex_collector import V2EXCollector

    collector = V2EXCollector(
        token=settings.v2ex_token,
        keyword_filter=PERMISSIVE_FILTER,
    )
    results = await collector.collect({
        "identifier": "hot",
        "hot_limit": 5,
    })
    print(f"\n  V2EX: {len(results)} posts collected")
    assert len(results) > 0, "V2EX should return at least 1 post"
    post = results[0]
    assert post.source == "v2ex"
    assert post.title
    print(f"  Sample: {post.title[:80]}")


# ──────────────────────────────────────────────
# 7. RSS — 少数派 (direct URL, no auth)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_rss_sspai_live():
    from app.collectors.rss_collector import RSSCollector

    collector = RSSCollector(
        rsshub_url=settings.rsshub_url,
        keyword_filter=PERMISSIVE_FILTER,
    )
    results = await collector.collect({
        "identifier": "https://sspai.com/feed",
        "hot_limit": 5,
        "language": "zh",
    })
    print(f"\n  RSS/少数派: {len(results)} items collected")
    assert len(results) > 0, "少数派 RSS should return at least 1 item"
    post = results[0]
    assert post.source == "rss"
    print(f"  Sample: {post.title[:80]}")


# ──────────────────────────────────────────────
# 8. RSS — 36kr via RSSHub
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_rss_36kr_live():
    from app.collectors.rss_collector import RSSCollector

    collector = RSSCollector(
        rsshub_url=settings.rsshub_url,
        keyword_filter=PERMISSIVE_FILTER,
    )
    results = await collector.collect({
        "identifier": "36kr/newsflash",
        "hot_limit": 5,
        "language": "zh",
    })
    print(f"\n  RSS/36kr: {len(results)} items collected")
    if len(results) == 0:
        pytest.skip("RSSHub returned no data (likely 502/503) — external service issue")
    post = results[0]
    assert post.source == "rss"
    print(f"  Sample: {post.title[:80]}")


# ──────────────────────────────────────────────
# 9. Jike (requires refresh_token)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_jike_collector_live():
    _skip_if_no_key("JIKE_REFRESH_TOKEN", settings.jike_refresh_token)

    from app.collectors.jike_collector import JikeCollector

    collector = JikeCollector(
        refresh_token=settings.jike_refresh_token,
        keyword_filter=PERMISSIVE_FILTER,
    )
    results = await collector.collect({
        "identifier": "553870e8e4b0cafb0a1bef68",
        "hot_limit": 5,
    })
    print(f"\n  Jike: {len(results)} posts collected")
    if len(results) == 0:
        pytest.skip("Jike returned no data (token may be expired) — external service issue")
    post = results[0]
    assert post.source == "jike"
    print(f"  Sample: {post.title[:80]}")


# ──────────────────────────────────────────────
# 10. Reddit (requires client_id + secret)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_reddit_collector_live():
    _skip_if_no_key("REDDIT_CLIENT_ID", settings.reddit_client_id)

    from app.collectors.reddit_collector import RedditCollector

    collector = RedditCollector(
        client_id=settings.reddit_client_id,
        client_secret=settings.reddit_client_secret,
        user_agent=settings.reddit_user_agent,
        keyword_filter=PERMISSIVE_FILTER,
    )
    results = await collector.collect({
        "identifier": "SaaS",
        "hot_limit": 5,
        "new_limit": 0,
    })
    print(f"\n  Reddit: {len(results)} posts collected")
    assert len(results) > 0, "Reddit should return at least 1 post"
    post = results[0]
    assert post.source == "reddit"
    print(f"  Sample: {post.title[:80]}")


# ──────────────────────────────────────────────
# 11. Product Hunt (requires token)
# ──────────────────────────────────────────────
@pytest.mark.anyio
async def test_producthunt_collector_live():
    _skip_if_no_key("PRODUCTHUNT_TOKEN", settings.producthunt_token)

    from app.collectors.producthunt_collector import ProductHuntCollector

    collector = ProductHuntCollector(
        token=settings.producthunt_token,
        keyword_filter=PERMISSIVE_FILTER,
    )
    results = await collector.collect({
        "identifier": "today",
        "hot_limit": 5,
        "min_votes": 0,
    })
    print(f"\n  Product Hunt: {len(results)} products collected")
    assert len(results) > 0, "Product Hunt should return at least 1 product"
    post = results[0]
    assert post.source == "producthunt"
    print(f"  Sample: {post.title[:80]} (votes={post.score})")
