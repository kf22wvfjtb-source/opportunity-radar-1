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

G2_BASE = "https://www.g2.com"


class G2Collector(BaseCollector):
    """Collector for G2 software reviews (scraping-based).

    Focuses on low-rating reviews (1-3 stars) as pain signals.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_reviews(self, html: str, product_slug: str) -> list[dict]:
        """Parse review data from G2 product review page HTML."""
        reviews = []

        # Match review blocks - G2 uses structured review containers
        # Look for review title and body patterns
        review_blocks = re.findall(
            r'<div[^>]*class="[^"]*review-content[^"]*"[^>]*>(.*?)</div>\s*</div>',
            html,
            re.DOTALL,
        )

        # Alternative: look for individual review elements
        # G2 review titles
        titles = re.findall(
            r'<h3[^>]*class="[^"]*review-title[^"]*"[^>]*>(.*?)</h3>',
            html,
            re.DOTALL,
        )

        # G2 review bodies (What do you dislike?)
        dislikes = re.findall(
            r'What do you dislike.*?<div[^>]*>(.*?)</div>',
            html,
            re.DOTALL | re.IGNORECASE,
        )

        # G2 star ratings
        ratings = re.findall(
            r'data-rating="(\d(?:\.\d)?)"',
            html,
        )

        # G2 "What do you like?" sections
        likes = re.findall(
            r'What do you like.*?<div[^>]*>(.*?)</div>',
            html,
            re.DOTALL | re.IGNORECASE,
        )

        # Build review objects from parsed data
        max_reviews = min(len(titles), 30)  # Safety cap
        for i in range(max_reviews):
            title = strip_html_tags(titles[i]) if i < len(titles) else ""
            dislike = strip_html_tags(dislikes[i]) if i < len(dislikes) else ""
            like = strip_html_tags(likes[i]) if i < len(likes) else ""
            rating = float(ratings[i]) if i < len(ratings) else 0.0

            if not title and not dislike:
                continue

            reviews.append({
                "title": title,
                "dislike": dislike,
                "like": like,
                "rating": rating,
            })

        return reviews

    async def _collect_product(
        self,
        slug: str,
        limit: int,
    ) -> list[CollectedPost]:
        """Collect reviews for a single G2 product."""
        # Focus on low-rating reviews (pain signals)
        url = f"{G2_BASE}/products/{slug}/reviews?rating=1-3"

        html = await fetch_page(url)
        if not html:
            logger.warning(f"G2: failed to fetch reviews for {slug}")
            return []

        reviews = self._parse_reviews(html, slug)
        results: list[CollectedPost] = []

        for review in reviews[:limit]:
            title = review["title"]
            content = review["dislike"] or review["like"]

            if self._filter and not self._filter.should_keep(f"{title} {content}"):
                continue

            source_id = f"g2_{hashlib.md5(f'{slug}_{title[:50]}'.encode()).hexdigest()[:12]}"

            results.append(
                CollectedPost(
                    source="g2",
                    source_id=source_id,
                    community=f"g2/{slug}",
                    language="en",
                    title=title,
                    content=content,
                    top_comments=[],
                    url=f"{G2_BASE}/products/{slug}/reviews",
                    score=int((5 - review["rating"]) * 20) if review["rating"] else 0,
                    num_comments=0,
                    author="",
                    posted_at=time.time(),
                    metadata_extra={
                        "rating": review["rating"],
                        "pros": review["like"],
                        "cons": review["dislike"],
                    },
                )
            )

        return results

    async def _collect_category(
        self,
        category_slug: str,
        limit: int,
    ) -> list[CollectedPost]:
        """Collect reviews from a G2 category page (scrape product links, then reviews)."""
        url = f"{G2_BASE}/categories/{category_slug}"

        html = await fetch_page(url)
        if not html:
            logger.warning(f"G2: failed to fetch category {category_slug}")
            return []

        # Extract product slugs from category page
        product_links = re.findall(
            r'href="/products/([^/"]+)"',
            html,
        )
        # Deduplicate and limit
        seen = set()
        unique_slugs = []
        for slug in product_links:
            if slug not in seen:
                seen.add(slug)
                unique_slugs.append(slug)
            if len(unique_slugs) >= 5:
                break

        results: list[CollectedPost] = []
        per_product = max(limit // len(unique_slugs), 3) if unique_slugs else limit

        for slug in unique_slugs:
            # Random delay between product fetches
            await asyncio.sleep(random.uniform(3, 5))
            product_reviews = await self._collect_product(slug, per_product)
            results.extend(product_reviews)

        return results[:limit]

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect reviews from G2.

        source_config expects:
            identifier: "product/{slug}" or "category/{slug}"
            hot_limit: number of reviews to fetch (default 20)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        if identifier.startswith("product/"):
            slug = identifier[len("product/"):]
            results = await self._collect_product(slug, limit)
        elif identifier.startswith("category/"):
            slug = identifier[len("category/"):]
            results = await self._collect_category(slug, limit)
        else:
            logger.warning(f"Unknown G2 identifier: {identifier}")
            return []

        logger.info(f"G2/{identifier}: {len(results)} reviews collected")
        return results
