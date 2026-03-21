import logging

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

ECHOJS_API = "https://echojs.com/api/getnews"


class EchoJSCollector(BaseCollector):
    """Collector for Echo JS articles via public JSON API.

    Echo JS is a JavaScript-focused community news site.
    No authentication required.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect articles from Echo JS.

        source_config expects:
            identifier: "latest" or "top"
            hot_limit: number of articles to fetch (default 25)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 25)

        if identifier not in ("latest", "top"):
            logger.warning(f"Unknown EchoJS identifier: {identifier}")
            return []

        url = f"{ECHOJS_API}/{identifier}/0/{min(limit, 30)}"

        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()
            except (httpx.HTTPError, Exception) as e:
                logger.warning(f"EchoJS API error: {e}")
                return []

        items = data.get("news", [])
        results: list[CollectedPost] = []

        for item in items[:limit]:
            title = item.get("title", "")
            content = title  # EchoJS items are link posts, title is the main content

            if self._filter and not self._filter.should_keep(title):
                continue

            item_id = item.get("id", "")
            source_id = f"echojs_{item_id}"

            posted_at = item.get("ctime", 0)
            if not posted_at:
                import time
                posted_at = time.time()

            results.append(
                CollectedPost(
                    source="echojs",
                    source_id=source_id,
                    community=f"echojs/{identifier}",
                    language="en",
                    title=title,
                    content=content,
                    top_comments=[],
                    url=item.get("url", ""),
                    score=int(item.get("up", 0)),
                    num_comments=int(item.get("comments", 0)),
                    author=item.get("username", ""),
                    posted_at=posted_at,
                    metadata_extra={
                        "echojs_url": f"https://echojs.com/news/{item_id}",
                    },
                )
            )

        logger.info(f"EchoJS/{identifier}: {len(results)} articles collected")
        return results
