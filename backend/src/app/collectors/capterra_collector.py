import asyncio
import hashlib
import logging
import random
import re
import time

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors._scraping_utils import (
    fetch_page,
    strip_html_tags,
)

logger = logging.getLogger(__name__)

CAPTERRA_BASE = "https://www.capterra.com"


class CapterraCollector(BaseCollector):
    """Collector for Capterra software reviews (scraping-based).

    Focuses on low-rating reviews as pain signals.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_reviews(self, html: str) -> list[dict]:
        """Parse review data from Capterra review page HTML."""
        reviews = []

        # Capterra review titles
        titles = re.findall(
            r'<h3[^>]*class="[^"]*review-title[^"]*"[^>]*>(.*?)</h3>',
            html,
            re.DOTALL,
        )

        # Overall ratings
        ratings = re.findall(
            r'overall-rating[^>]*>.*?(\d(?:\.\d)?)\s*(?:out of|/)',
            html,
            re.DOTALL | re.IGNORECASE,
        )

        # Cons / disadvantages sections
        cons = re.findall(
            r'(?:Cons|Disadvantages|What I don.t like).*?<(?:p|div|span)[^>]*>(.*?)</(?:p|div|span)>',
            html,
            re.DOTALL | re.IGNORECASE,
        )

        # Pros / advantages sections
        pros = re.findall(
            r'(?:Pros|Advantages|What I like).*?<(?:p|div|span)[^>]*>(.*?)</(?:p|div|span)>',
            html,
            re.DOTALL | re.IGNORECASE,
        )

        max_reviews = min(len(titles) if titles else len(cons), 30)
        for i in range(max_reviews):
            title = strip_html_tags(titles[i]) if i < len(titles) else ""
            con = strip_html_tags(cons[i]) if i < len(cons) else ""
            pro = strip_html_tags(pros[i]) if i < len(pros) else ""
            rating = float(ratings[i]) if i < len(ratings) else 0.0

            if not title and not con:
                continue

            reviews.append({
                "title": title,
                "cons": con,
                "pros": pro,
                "rating": rating,
            })

        return reviews

    async def _collect_category(
        self,
        category_slug: str,
        limit: int,
    ) -> list[CollectedPost]:
        """Collect reviews from a Capterra category page."""
        url = f"{CAPTERRA_BASE}/{category_slug}"

        html = await fetch_page(url)
        if not html:
            logger.warning(f"Capterra: failed to fetch category {category_slug}")
            return []

        # Extract product links from category listing
        product_links = re.findall(
            r'href="(/reviews/\d+/[^"]+)"',
            html,
        )

        seen = set()
        unique_links = []
        for link in product_links:
            if link not in seen:
                seen.add(link)
                unique_links.append(link)
            if len(unique_links) >= 5:
                break

        results: list[CollectedPost] = []
        per_product = max(limit // len(unique_links), 3) if unique_links else limit

        for link in unique_links:
            await asyncio.sleep(random.uniform(3, 5))

            review_html = await fetch_page(f"{CAPTERRA_BASE}{link}")
            if not review_html:
                continue

            reviews = self._parse_reviews(review_html)

            # Extract product name from link
            product_name = link.split("/")[-1].replace("-", " ").title()

            for review in reviews[:per_product]:
                title = review["title"]
                content = review["cons"] or review["pros"]

                if self._filter and not self._filter.should_keep(f"{title} {content}"):
                    continue

                source_id = f"capterra_{hashlib.md5(f'{link}_{title[:50]}'.encode()).hexdigest()[:12]}"

                results.append(
                    CollectedPost(
                        source="capterra",
                        source_id=source_id,
                        community=f"capterra/{category_slug}",
                        language="en",
                        title=f"{product_name}: {title}" if title else product_name,
                        content=content,
                        top_comments=[],
                        url=f"{CAPTERRA_BASE}{link}",
                        score=int((5 - review["rating"]) * 20) if review["rating"] else 0,
                        num_comments=0,
                        author="",
                        posted_at=time.time(),
                        metadata_extra={
                            "rating": review["rating"],
                            "pros": review["pros"],
                            "cons": review["cons"],
                        },
                    )
                )

        return results[:limit]

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect reviews from Capterra.

        source_config expects:
            identifier: "category/{slug}" (e.g. "category/project-management-software")
            hot_limit: number of reviews to fetch (default 20)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        if identifier.startswith("category/"):
            slug = identifier[len("category/"):]
            results = await self._collect_category(slug, limit)
        else:
            logger.warning(f"Unknown Capterra identifier: {identifier}")
            return []

        logger.info(f"Capterra/{identifier}: {len(results)} reviews collected")
        return results
