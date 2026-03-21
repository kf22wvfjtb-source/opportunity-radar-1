import hashlib
import logging
import re
import time

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)


class MastodonCollector(BaseCollector):
    """Collector for Mastodon posts via public API.

    Searches by hashtag on a given instance. No authentication required.
    """

    def __init__(
        self,
        instance_url: str = "https://mastodon.social",
        keyword_filter: KeywordFilter | None = None,
    ):
        self._instance = instance_url.rstrip("/")
        self._filter = keyword_filter

    def _strip_html(self, html: str) -> str:
        """Remove HTML tags from Mastodon content."""
        if not html:
            return ""
        clean = re.sub(r"<[^>]+>", " ", html)
        return re.sub(r"\s+", " ", clean).strip()

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect posts from Mastodon.

        source_config expects:
            identifier: "tag:{hashtag}" (e.g. "tag:buildinpublic")
            hot_limit: number of posts to fetch (default 20)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        if not identifier.startswith("tag:"):
            logger.warning(f"Unknown Mastodon identifier: {identifier}")
            return []

        tag = identifier[len("tag:"):]
        url = f"{self._instance}/api/v1/timelines/tag/{tag}"
        params = {"limit": min(limit, 40)}

        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                statuses = resp.json()
            except (httpx.HTTPError, Exception) as e:
                logger.warning(f"Mastodon API error: {e}")
                return []

        results: list[CollectedPost] = []

        for status in statuses[:limit]:
            content_html = status.get("content", "")
            content = self._strip_html(content_html)

            if not content or len(content) < 10:
                continue

            if self._filter and not self._filter.should_keep(content):
                continue

            status_id = status.get("id", "")
            source_id = f"mastodon_{status_id}"

            account = status.get("account", {})
            author = account.get("username", "") or account.get("acct", "")

            posted_at = time.time()
            created = status.get("created_at", "")
            if created:
                try:
                    from datetime import datetime
                    dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                    posted_at = dt.timestamp()
                except (ValueError, TypeError):
                    pass

            reblogs = status.get("reblogs_count", 0)
            favs = status.get("favourites_count", 0)

            # Use first line as title, rest as content
            lines = content.split(". ", 1)
            title = lines[0][:120]

            results.append(
                CollectedPost(
                    source="mastodon",
                    source_id=source_id,
                    community=f"mastodon/#{tag}",
                    language=status.get("language", "en") or "en",
                    title=title,
                    content=content,
                    top_comments=[],
                    url=status.get("url", ""),
                    score=reblogs + favs,
                    num_comments=status.get("replies_count", 0),
                    author=author,
                    posted_at=posted_at,
                    metadata_extra={
                        "reblogs": reblogs,
                        "favourites": favs,
                        "instance": self._instance,
                        "tags": [t.get("name", "") for t in status.get("tags", [])],
                    },
                )
            )

        logger.info(f"Mastodon/#{tag}: {len(results)} posts collected")
        return results
