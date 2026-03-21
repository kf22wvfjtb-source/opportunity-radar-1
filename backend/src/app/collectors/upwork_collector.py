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

UPWORK_SEARCH_URL = "https://www.upwork.com/nx/search/jobs/"


class UpworkCollector(BaseCollector):
    """Collector for Upwork job postings (scraping-based).

    Searches public job listings to identify paid demand signals.

    Note: Upwork pages are dynamically rendered. If scraping yields insufficient
    data, consider using RSSCollector with alternative job board RSS feeds
    (e.g., RemoteOK, We Work Remotely) as a fallback.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_jobs(self, html: str) -> list[dict]:
        """Parse job data from Upwork search results HTML.

        Upwork is heavily JS-rendered, so we try to extract from server-rendered
        content and fall back to any structured data we can find.
        """
        jobs = []

        # Try to find job data in structured script tags (JSON-LD or Next.js data)
        json_matches = re.findall(
            r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
            html,
            re.DOTALL,
        )

        # Try to find job titles from rendered HTML
        titles = re.findall(
            r'<h2[^>]*class="[^"]*job-title[^"]*"[^>]*>.*?<a[^>]*>(.*?)</a>',
            html,
            re.DOTALL,
        )

        # Alternative title pattern
        if not titles:
            titles = re.findall(
                r'data-test="job-title[^"]*"[^>]*>(.*?)</',
                html,
                re.DOTALL,
            )

        # Job descriptions
        descriptions = re.findall(
            r'<p[^>]*class="[^"]*job-description[^"]*"[^>]*>(.*?)</p>',
            html,
            re.DOTALL,
        )

        if not descriptions:
            descriptions = re.findall(
                r'data-test="job-description[^"]*"[^>]*>(.*?)</',
                html,
                re.DOTALL,
            )

        # Budget/price
        budgets = re.findall(
            r'(?:Budget|Fixed.price).*?(\$[\d,]+(?:\.\d{2})?)',
            html,
            re.IGNORECASE,
        )

        # Hourly rates
        hourly_rates = re.findall(
            r'(\$[\d,]+(?:\.\d{2})?)\s*-\s*(\$[\d,]+(?:\.\d{2})?)\s*/hr',
            html,
        )

        # Skills
        skills_blocks = re.findall(
            r'<span[^>]*class="[^"]*skill[^"]*"[^>]*>(.*?)</span>',
            html,
            re.DOTALL,
        )

        # Job URLs
        job_urls = re.findall(
            r'href="(/jobs/[^"?]+)',
            html,
        )

        max_jobs = min(len(titles), 30) if titles else 0
        for i in range(max_jobs):
            title = strip_html_tags(titles[i])
            desc = strip_html_tags(descriptions[i]) if i < len(descriptions) else ""
            budget = budgets[i] if i < len(budgets) else ""
            url = job_urls[i] if i < len(job_urls) else ""

            # Parse budget as numeric score
            budget_score = 0
            if budget:
                try:
                    budget_score = int(re.sub(r'[^\d]', '', budget))
                except ValueError:
                    pass
            elif i < len(hourly_rates):
                try:
                    high = int(re.sub(r'[^\d]', '', hourly_rates[i][1]))
                    budget_score = high * 160  # Approximate monthly value
                except (ValueError, IndexError):
                    pass

            if not title:
                continue

            jobs.append({
                "title": title,
                "description": desc,
                "budget": budget,
                "budget_score": budget_score,
                "url": url,
                "skills": [strip_html_tags(s) for s in skills_blocks[i * 5:(i + 1) * 5]] if skills_blocks else [],
            })

        return jobs

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect job postings from Upwork.

        source_config expects:
            identifier: "search:{keyword}" (e.g. "search:python automation tool")
            hot_limit: number of jobs to fetch (default 20)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        if not identifier.startswith("search:"):
            logger.warning(f"Unknown Upwork identifier: {identifier}")
            return []

        keyword = identifier[len("search:"):]

        url = f"{UPWORK_SEARCH_URL}?q={keyword}&sort=recency"
        html = await fetch_page(url)

        if not html:
            logger.warning(f"Upwork: failed to fetch search results for '{keyword}'")
            return []

        jobs = self._parse_jobs(html)
        results: list[CollectedPost] = []

        for job in jobs[:limit]:
            title = job["title"]
            content = job["description"]

            if self._filter and not self._filter.should_keep(f"{title} {content}"):
                continue

            source_id = f"upwork_{hashlib.md5(f'{keyword}_{title[:50]}'.encode()).hexdigest()[:12]}"
            job_url = f"https://www.upwork.com{job['url']}" if job["url"] else UPWORK_SEARCH_URL

            results.append(
                CollectedPost(
                    source="upwork",
                    source_id=source_id,
                    community=f"upwork/search:{keyword}",
                    language="en",
                    title=title,
                    content=content,
                    top_comments=[],
                    url=job_url,
                    score=job["budget_score"],
                    num_comments=0,
                    author="",
                    posted_at=time.time(),
                    metadata_extra={
                        "budget": job["budget"],
                        "skills": job["skills"],
                    },
                )
            )

        logger.info(
            f"Upwork/search:{keyword}: {len(results)} jobs collected "
            f"(out of {len(jobs)} parsed)"
        )
        return results
