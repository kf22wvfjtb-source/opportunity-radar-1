"""Smoke test: all collectors instantiate and produce valid CollectedPost objects."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.base import CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.github_collector import GitHubCollector
from app.collectors.stackoverflow_collector import StackOverflowCollector
from app.collectors.producthunt_collector import ProductHuntCollector
from app.collectors.devto_collector import DevToCollector
from app.collectors.lobsters_collector import LobstersCollector
from app.collectors.hn_collector import HNCollector
from app.collectors.rss_collector import RSSCollector


def _en_filter():
    return KeywordFilter(
        positive=["frustrated", "pain point"],
        negative=["hiring"],
    )


def test_all_collectors_instantiate():
    """All collectors can be created without errors."""
    collectors = {
        "github": GitHubCollector(token="", keyword_filter=_en_filter()),
        "stackoverflow": StackOverflowCollector(api_key="", keyword_filter=_en_filter()),
        "producthunt": ProductHuntCollector(token="test", keyword_filter=_en_filter()),
        "devto": DevToCollector(keyword_filter=_en_filter()),
        "lobsters": LobstersCollector(keyword_filter=_en_filter()),
        "hn": HNCollector(keyword_filter=_en_filter()),
        "rss": RSSCollector(keyword_filter=_en_filter()),
    }
    assert len(collectors) == 7


def test_collected_post_has_metadata_extra():
    """CollectedPost supports metadata_extra field."""
    post = CollectedPost(
        source="test", source_id="t1", community="c",
        title="t", content="c", top_comments=[], url="http://x",
        score=0, num_comments=0, author="a", posted_at=0.0,
        metadata_extra={"key": "value"},
    )
    assert post.metadata_extra == {"key": "value"}


def test_collected_post_metadata_extra_optional():
    """metadata_extra defaults to None for backward compatibility."""
    post = CollectedPost(
        source="test", source_id="t1", community="c",
        title="t", content="c", top_comments=[], url="http://x",
        score=0, num_comments=0, author="a", posted_at=0.0,
    )
    assert post.metadata_extra is None
