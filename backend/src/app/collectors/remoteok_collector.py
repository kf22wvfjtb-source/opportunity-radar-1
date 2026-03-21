import hashlib
import json
import logging
import re
import time

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter
from app.collectors._scraping_utils import fetch_page

logger = logging.getLogger(__name__)

REMOTEOK_BASE = "https://remoteok.com"


class RemoteOKCollector(BaseCollector):
    """Collector for RemoteOK job postings (scraping-based).

    Parses structured JSON-LD JobPosting data from search results.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_jobs(self, html: str) -> list[dict]:
        """Parse job data from RemoteOK page HTML via JSON-LD."""
        jobs = []

        json_ld_blocks = re.findall(
            r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
            html,
            re.DOTALL,
        )

        for block in json_ld_blocks:
            try:
                data = json.loads(block.strip())
            except (json.JSONDecodeError, ValueError):
                continue

            if not isinstance(data, dict) or data.get("@type") != "JobPosting":
                continue

            title = data.get("title", "")
            description = data.get("description", "")
            company_info = data.get("hiringOrganization", {})
            company = company_info.get("name", "") if isinstance(company_info, dict) else ""
            date_posted = data.get("datePosted", "")

            # Parse salary
            salary_min = 0
            salary_max = 0
            salary_str = ""
            base_salary = data.get("baseSalary", {})
            if isinstance(base_salary, dict):
                value = base_salary.get("value", {})
                if isinstance(value, dict):
                    salary_min = value.get("minValue", 0) or 0
                    salary_max = value.get("maxValue", 0) or 0
                    if salary_min or salary_max:
                        currency = base_salary.get("currency", "USD")
                        salary_str = f"{currency} {salary_min:,}-{salary_max:,}/yr"

            # Parse posted timestamp
            posted_at = time.time()
            if date_posted:
                try:
                    from datetime import datetime, timezone
                    dt = datetime.fromisoformat(date_posted.replace("Z", "+00:00"))
                    posted_at = dt.timestamp()
                except (ValueError, TypeError):
                    pass

            # Extract job URL from page data attributes
            job_url = data.get("url", "")

            if not title:
                continue

            jobs.append({
                "title": title,
                "company": company,
                "description": description,
                "salary_min": salary_min,
                "salary_max": salary_max,
                "salary_str": salary_str,
                "posted_at": posted_at,
                "url": job_url,
            })

        return jobs

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect job postings from RemoteOK.

        source_config expects:
            identifier: "search:{keyword}" (e.g. "search:python")
            hot_limit: number of jobs to fetch (default 20)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        if not identifier.startswith("search:"):
            logger.warning(f"Unknown RemoteOK identifier: {identifier}")
            return []

        keyword = identifier[len("search:"):]
        # RemoteOK URL format: /remote-{keyword}-jobs
        slug = keyword.lower().replace(" ", "-")
        url = f"{REMOTEOK_BASE}/remote-{slug}-jobs"

        html = await fetch_page(url)
        if not html:
            logger.warning(f"RemoteOK: failed to fetch jobs for '{keyword}'")
            return []

        jobs = self._parse_jobs(html)
        results: list[CollectedPost] = []

        for job in jobs[:limit]:
            title = job["title"]
            company = job["company"]
            description = job["description"]
            display_title = f"{title} @ {company}" if company else title

            if self._filter and not self._filter.should_keep(f"{display_title} {description}"):
                continue

            source_id = f"remoteok_{hashlib.md5(f'{keyword}_{title[:50]}_{company}'.encode()).hexdigest()[:12]}"
            job_url = job["url"] or url

            results.append(
                CollectedPost(
                    source="remoteok",
                    source_id=source_id,
                    community=f"remoteok/search:{keyword}",
                    language="en",
                    title=display_title,
                    content=description,
                    top_comments=[],
                    url=job_url,
                    score=job["salary_max"],
                    num_comments=0,
                    author=company,
                    posted_at=job["posted_at"],
                    metadata_extra={
                        "company": company,
                        "salary": job["salary_str"],
                        "salary_min": job["salary_min"],
                        "salary_max": job["salary_max"],
                    },
                )
            )

        logger.info(
            f"RemoteOK/search:{keyword}: {len(results)} jobs collected "
            f"(out of {len(jobs)} parsed)"
        )
        return results
