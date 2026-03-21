import calendar
import hashlib
import logging
import re
import time
from urllib.parse import urlparse

import feedparser
import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)


def _strip_html_tags(html: str) -> str:
    """Remove HTML tags and collapse whitespace."""
    if not html:
        return ""
    clean = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", clean).strip()


def _parse_timestamp(entry: dict) -> float:
    """Extract a Unix timestamp from a feedparser entry, falling back to now."""
    for field in ("published_parsed", "updated_parsed"):
        parsed = entry.get(field)
        if parsed:
            try:
                return float(calendar.timegm(parsed))
            except (TypeError, ValueError, OverflowError):
                continue
    return time.time()


def _extract_content(entry: dict) -> str:
    """Extract plain-text content from a feedparser entry."""
    if entry.get("content"):
        for c in entry["content"]:
            if c.get("value"):
                return _strip_html_tags(c["value"])
    if entry.get("summary"):
        return _strip_html_tags(entry["summary"])
    return ""


def _extract_source_id(entry: dict) -> str:
    """Extract a unique ID from a feedparser entry (GUID or link)."""
    return entry.get("id") or entry.get("link") or ""


class RSSCollector(BaseCollector):
    """Collector for RSS/Atom feeds, including RSSHub-proxied sources."""

    def __init__(
        self,
        rsshub_url: str = "https://rsshub.app",
        keyword_filter: KeywordFilter | None = None,
        keyword_filters: dict[str, KeywordFilter] | None = None,
    ):
        self._rsshub_url = rsshub_url.rstrip("/")
        self._filter = keyword_filter
        self._filters = keyword_filters or {}

    def _build_feed_url(self, identifier: str) -> str:
        """Build the full feed URL from an identifier.

        If identifier starts with http(s), treat as direct URL.
        Otherwise, prepend the RSSHub base URL.
        """
        if identifier.startswith(("http://", "https://")):
            return identifier
        return f"{self._rsshub_url}/{identifier.lstrip('/')}"

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 30)
        language = source_config.get("language", "zh")
        max_age_hours = source_config.get("max_age_hours", 0)
        feed_url = self._build_feed_url(identifier)

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
                    feed_url,
                    headers={"User-Agent": "OpportunityRadar/0.1"},
                    follow_redirects=True,
                )
                resp.raise_for_status()
                raw_feed = resp.text
        except (httpx.HTTPError, Exception) as e:
            logger.error(f"Failed to fetch RSS feed {feed_url}: {e}")
            return []

        feed = feedparser.parse(raw_feed)
        if feed.bozo and not feed.entries:
            logger.warning(
                f"RSS feed parse error for {feed_url}: {feed.bozo_exception}"
            )
            return []

        if identifier.startswith(("http://", "https://")):
            community = urlparse(identifier).netloc
        else:
            community = identifier

        now = time.time()
        age_cutoff = now - max_age_hours * 3600 if max_age_hours > 0 else 0

        seen_titles: set[str] = set()
        results: list[CollectedPost] = []
        for entry in feed.entries[:limit]:
            title = entry.get("title", "")
            content = _extract_content(entry)
            source_id = _extract_source_id(entry)
            if not source_id:
                continue

            posted_at = _parse_timestamp(entry)
            if age_cutoff and posted_at < age_cutoff:
                continue

            # Deduplicate by title (some feeds publish preview + full versions)
            title_key = title.strip().lower()
            if title_key in seen_titles:
                continue
            seen_titles.add(title_key)

            source_id = f"rss_{source_id}"
            if len(source_id) > 250:
                source_id = f"rss_{hashlib.md5(source_id.encode()).hexdigest()}"

            kw_filter = self._filters.get(language, self._filter)
            if kw_filter and not kw_filter.should_keep(title):
                continue

            results.append(
                CollectedPost(
                    source="rss",
                    source_id=source_id,
                    community=community,
                    language=language,
                    title=title,
                    content=content,
                    top_comments=[],
                    url=entry.get("link", feed_url),
                    score=0,
                    num_comments=0,
                    author=entry.get("author", ""),
                    posted_at=posted_at,
                )
            )

        logger.info(
            f"RSS/{identifier}: {len(results)} items collected "
            f"(out of {len(feed.entries[:limit])} entries)"
        )
        return results
