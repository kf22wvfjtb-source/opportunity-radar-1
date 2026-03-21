import hashlib
import logging
import re
import time

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors._scraping_utils import (
    fetch_page,
    strip_html_tags,
)

logger = logging.getLogger(__name__)

TRUSTRADIUS_BASE = "https://www.trustradius.com"


class TrustRadiusCollector(BaseCollector):
    """Collector for TrustRadius software reviews (scraping-based).

    Focuses on low-rating reviews as pain signals.
    TrustRadius uses a 1-10 rating scale.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_reviews(self, html: str) -> list[dict]:
        """Parse review data from TrustRadius product review page HTML."""
        reviews = []

        # Split by review article blocks
        articles = re.findall(
            r'ReviewNew_article[^"]*"[^>]*>(.*?)(?=ReviewNew_article|ReviewsBody_reviews-list)',
            html,
            re.DOTALL,
        )

        for article in articles[:30]:
            # Title
            title_match = re.findall(r'<h\d[^>]*>(.*?)</h\d>', article)
            title = strip_html_tags(title_match[0]) if title_match else ""

            # Pros
            pros_match = re.findall(
                r'pros-list.*?<ul[^>]*>(.*?)</ul>', article, re.DOTALL
            )
            pros_items = []
            if pros_match:
                pros_items = [
                    strip_html_tags(li)
                    for li in re.findall(r'<li[^>]*>(.*?)</li>', pros_match[0], re.DOTALL)
                ]

            # Cons
            cons_match = re.findall(
                r'cons-list.*?<ul[^>]*>(.*?)</ul>', article, re.DOTALL
            )
            cons_items = []
            if cons_match:
                cons_items = [
                    strip_html_tags(li)
                    for li in re.findall(r'<li[^>]*>(.*?)</li>', cons_match[0], re.DOTALL)
                ]

            # Review text
            text_match = re.findall(
                r'question-text[^>]*>(.*?)</div>', article, re.DOTALL
            )
            text = strip_html_tags(text_match[0]) if text_match else ""

            # Rating (1-10 scale)
            rating_match = re.findall(r'data-rating="([\d.]+)"', article)
            rating = float(rating_match[0]) if rating_match else 0.0

            if not title and not cons_items and not text:
                continue

            reviews.append({
                "title": title,
                "pros": "; ".join(pros_items),
                "cons": "; ".join(cons_items),
                "text": text,
                "rating": rating,
            })

        return reviews

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect reviews from TrustRadius.

        source_config expects:
            identifier: "product/{slug}" (e.g. "product/asana")
            hot_limit: number of reviews to fetch (default 20)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        if not identifier.startswith("product/"):
            logger.warning(f"Unknown TrustRadius identifier: {identifier}")
            return []

        slug = identifier[len("product/"):]
        url = f"{TRUSTRADIUS_BASE}/products/{slug}/reviews"

        html = await fetch_page(url)
        if not html:
            logger.warning(f"TrustRadius: failed to fetch reviews for {slug}")
            return []

        reviews = self._parse_reviews(html)
        results: list[CollectedPost] = []

        for review in reviews[:limit]:
            title = review["title"]
            content = review["cons"] or review["text"] or review["pros"]

            if self._filter and not self._filter.should_keep(f"{title} {content}"):
                continue

            source_id = f"trustradius_{hashlib.md5(f'{slug}_{title[:50]}'.encode()).hexdigest()[:12]}"

            # Convert 1-10 scale to pain score: lower rating = higher score
            pain_score = int((10 - review["rating"]) * 10) if review["rating"] else 0

            results.append(
                CollectedPost(
                    source="trustradius",
                    source_id=source_id,
                    community=f"trustradius/{slug}",
                    language="en",
                    title=title,
                    content=content,
                    top_comments=[],
                    url=f"{TRUSTRADIUS_BASE}/products/{slug}/reviews",
                    score=pain_score,
                    num_comments=0,
                    author="",
                    posted_at=time.time(),
                    metadata_extra={
                        "rating": review["rating"],
                        "rating_scale": 10,
                        "pros": review["pros"],
                        "cons": review["cons"],
                        "review_text": review["text"],
                    },
                )
            )

        logger.info(f"TrustRadius/{slug}: {len(results)} reviews collected")
        return results
