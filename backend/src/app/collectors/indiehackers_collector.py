import hashlib
import logging
import re
import time

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors._scraping_utils import fetch_page, strip_html_tags

logger = logging.getLogger(__name__)

INDIEHACKERS_BASE = "https://www.indiehackers.com"


class IndieHackersCollector(BaseCollector):
    """Collector for IndieHackers posts (Playwright-based).

    Scrapes the front page or product pages for startup/product discussions.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_posts(self, html: str) -> list[dict]:
        """Parse post data from IndieHackers rendered HTML."""
        posts = []

        # Extract meaningful links with titles (links with text > 30 chars)
        a_tags = re.findall(
            r'<a[^>]*href="([^"]*(?:/post/|/product/)[^"]*)"[^>]*>(.*?)</a>',
            html,
            re.DOTALL,
        )

        seen_urls = set()
        for href, raw_text in a_tags:
            text = strip_html_tags(raw_text).strip()
            if len(text) < 20:
                continue

            # Normalize URL
            url = href if href.startswith("http") else f"{INDIEHACKERS_BASE}{href}"
            if url in seen_urls:
                continue
            seen_urls.add(url)

            # Split "Product: Title" format
            product = ""
            title = text
            if ": " in text and "/product/" in href:
                parts = text.split(": ", 1)
                product = parts[0]
                title = parts[1]

            posts.append({
                "title": title,
                "product": product,
                "url": url,
            })

        return posts

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect posts from IndieHackers.

        source_config expects:
            identifier: "trending" or "newest"
            hot_limit: number of posts to fetch (default 20)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        if identifier == "trending":
            url = f"{INDIEHACKERS_BASE}/"
        elif identifier == "newest":
            url = f"{INDIEHACKERS_BASE}/posts?sorting=newest"
        else:
            logger.warning(f"Unknown IndieHackers identifier: {identifier}")
            return []

        html = await fetch_page(url, extra_wait=8.0)
        if not html:
            logger.warning(f"IndieHackers: failed to fetch {identifier}")
            return []

        posts = self._parse_posts(html)
        results: list[CollectedPost] = []

        for post in posts[:limit]:
            title = post["title"]
            product = post["product"]
            content = f"{product}: {title}" if product else title

            if self._filter and not self._filter.should_keep(content):
                continue

            source_id = f"ih_{hashlib.md5(post['url'].encode()).hexdigest()[:12]}"

            results.append(
                CollectedPost(
                    source="indiehackers",
                    source_id=source_id,
                    community=f"indiehackers/{identifier}",
                    language="en",
                    title=title,
                    content=content,
                    top_comments=[],
                    url=post["url"],
                    score=0,
                    num_comments=0,
                    author="",
                    posted_at=time.time(),
                    metadata_extra={
                        "product": product,
                    },
                )
            )

        logger.info(f"IndieHackers/{identifier}: {len(results)} posts collected")
        return results
