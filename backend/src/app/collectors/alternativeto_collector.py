import hashlib
import json
import logging
import re
import time

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors._scraping_utils import fetch_page, strip_html_tags

logger = logging.getLogger(__name__)

ALTERNATIVETO_BASE = "https://alternativeto.net"


class AlternativeToCollector(BaseCollector):
    """Collector for AlternativeTo alternative software listings (Playwright-based).

    Scrapes the alternatives page for a given software product.
    Useful for identifying user migration signals and competitor landscape.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_alternatives(self, html: str, target_slug: str) -> list[dict]:
        """Parse alternative app listings from AlternativeTo page HTML."""
        alternatives = []

        # Get app names from JSON-LD ItemList
        json_ld_blocks = re.findall(
            r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
            html,
            re.DOTALL,
        )
        app_names = []
        for block in json_ld_blocks:
            try:
                data = json.loads(block.strip())
                if data.get("@type") == "ItemList":
                    for item in data.get("itemListElement", []):
                        name = item.get("name", "")
                        url = item.get("url", "")
                        if name:
                            slug = url.rstrip("/").split("/")[-2] if "/software/" in url else ""
                            app_names.append({"name": name, "slug": slug, "url": url})
            except (json.JSONDecodeError, ValueError):
                continue

        # Get descriptions from app item blocks
        app_blocks = re.findall(
            r'app-item-container[^>]*>(.*?)(?=app-item-container|$)',
            html,
            re.DOTALL,
        )

        for i, block in enumerate(app_blocks):
            # Extract description text (first long text in block)
            texts = re.findall(r'>([^<]{30,})<', block)
            description = ""
            for t in texts:
                cleaned = strip_html_tags(t).strip()
                # Skip boilerplate
                if "copy a direct link" in cleaned.lower() or "spam" in cleaned.lower():
                    continue
                if len(cleaned) > 30:
                    description = cleaned
                    break

            # Match with JSON-LD data
            name = app_names[i]["name"] if i < len(app_names) else ""
            slug = app_names[i]["slug"] if i < len(app_names) else ""
            url = app_names[i]["url"] if i < len(app_names) else ""

            if not name:
                # Try to extract from link
                name_match = re.findall(r'href="/software/([^/"]+)/about/"[^>]*>([^<]+)', block)
                if name_match:
                    slug, name = name_match[0][0], name_match[0][1].strip()

            if not name:
                continue

            alternatives.append({
                "name": name,
                "slug": slug,
                "description": description,
                "url": url or f"{ALTERNATIVETO_BASE}/software/{slug}/about/",
            })

        # Also extract user comments (positive/negative opinions)
        comments = []
        comment_blocks = re.findall(
            r'group/comment[^>]*>(.*?)(?=group/comment|md_Comments)',
            html,
            re.DOTALL,
        )
        for block in comment_blocks:
            text = strip_html_tags(block)
            sentiment = "negative" if "Negative comment" in block else "positive" if "Positive comment" in block else "neutral"
            # Clean up boilerplate
            text = re.sub(r'Copy a direct link.*', '', text).strip()
            text = re.sub(r'If this applist.*', '', text).strip()
            if len(text) > 20:
                comments.append({"text": text, "sentiment": sentiment})

        return alternatives, comments

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect alternative software listings from AlternativeTo.

        source_config expects:
            identifier: "software/{slug}" (e.g. "software/asana")
            hot_limit: number of alternatives to fetch (default 20)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        if not identifier.startswith("software/"):
            logger.warning(f"Unknown AlternativeTo identifier: {identifier}")
            return []

        slug = identifier[len("software/"):]
        url = f"{ALTERNATIVETO_BASE}/software/{slug}/"

        html = await fetch_page(url, extra_wait=5.0)
        if not html:
            logger.warning(f"AlternativeTo: failed to fetch alternatives for {slug}")
            return []

        alternatives, comments = self._parse_alternatives(html, slug)
        results: list[CollectedPost] = []

        # Create posts from alternatives
        for alt in alternatives[:limit]:
            title = f"{alt['name']} (alternative to {slug})"
            content = alt["description"] or f"{alt['name']} is listed as an alternative to {slug}"

            if self._filter and not self._filter.should_keep(f"{title} {content}"):
                continue

            alt_name = alt["name"]
            source_id = f"altto_{hashlib.md5(f'{slug}_{alt_name}'.encode()).hexdigest()[:12]}"

            results.append(
                CollectedPost(
                    source="alternativeto",
                    source_id=source_id,
                    community=f"alternativeto/{slug}",
                    language="en",
                    title=title,
                    content=content,
                    top_comments=[
                        {"author": "", "body": c["text"], "score": 1 if c["sentiment"] == "positive" else -1}
                        for c in comments[:5]
                    ],
                    url=alt["url"],
                    score=0,
                    num_comments=len(comments),
                    author="",
                    posted_at=time.time(),
                    metadata_extra={
                        "alternative_to": slug,
                        "alternative_name": alt["name"],
                        "alternative_slug": alt["slug"],
                    },
                )
            )

        logger.info(f"AlternativeTo/{slug}: {len(results)} alternatives collected")
        return results
