import logging
import time

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

FREELANCER_API = "https://www.freelancer.com/api/projects/0.1/projects/active"

# Curated Freelancer job/skill category IDs for tech filtering.
# See design doc: docs/plans/2026-03-05-freelancer-collector-optimization-design.md

SOFTWARE_DEV_JOB_IDS = [
    613, 116, 2299,          # Software Dev, Architecture, Engineering
    13, 9, 979,              # Python, JavaScript, TypeScript
    759, 1126, 704, 2376,    # React, Vue, Angular, Next.js
    500, 598, 113, 1094, 2688,  # Node, Express, Django, Flask, FastAPI
    1088, 1092, 1093, 1031,  # Full Stack, Backend, Frontend, Web Dev
    44, 1067, 59, 1315, 1314,  # Mobile, iOS, Android, Flutter, React Native
    1087, 2164, 2165, 1240, 1935,  # API, API Dev, API Integration, REST, GraphQL
    2211, 2695, 872, 2723, 414,  # Microservices, SaaS, Plugin, WP Plugin, Chrome
]

AI_ML_JOB_IDS = [
    913, 292, 1601,          # AI, ML, Deep Learning
    2986, 3028, 2966, 3101,  # AI Dev, AI Agents, LLMs, LLM Integration
    2946, 2944, 2916,        # LLM Prompt Eng, ChatGPT Integration, AI Chatbot Dev
    2068, 2918, 2919, 2607,  # Chatbot, Bot Dev, AI Model Dev, NLP
    761, 2761, 1420,         # Data Science, Data Engineer, Data Analysis
]

INFRA_EXTENDED_JOB_IDS = [
    1002, 1541, 1678,        # Docker, Kubernetes, DevOps
    89, 1184, 279, 1610, 1103,  # Cloud, GCP, Azure, MS Azure, AWS Lambda
    607, 1254, 698, 709, 673,  # PostgreSQL, MongoDB, Redis, DB Dev, DB Programming
    989, 2061,               # Blockchain, Smart Contracts
    1177, 191,               # IoT, Embedded Software
    1977, 1323, 1475,        # Automation, Process Automation, RPA
    95,                      # Web Scraping
    73, 996, 33,             # Computer Security, Pentesting, Web Security
    668,                     # Game Development
]

CATEGORY_GROUPS: dict[str, list[int]] = {
    "software_dev": SOFTWARE_DEV_JOB_IDS,
    "ai_ml": AI_ML_JOB_IDS,
    "infra_extended": INFRA_EXTENDED_JOB_IDS,
    "all_tech": SOFTWARE_DEV_JOB_IDS + AI_ML_JOB_IDS + INFRA_EXTENDED_JOB_IDS,
}

MIN_BUDGET_USD = 50


class FreelancerCollector(BaseCollector):
    """Collector for Freelancer.com project postings via public REST API.

    Supports two identifier modes:
    - "search:{keyword}": Keyword search, auto-filtered to tech categories.
    - "category:{group}": Browse by curated category group (software_dev, ai_ml, all_tech, etc.).
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter
        self._seen_ids: set[str] = set()

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        params, community = self._build_params(identifier, limit)
        if params is None:
            return []

        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                resp = await client.get(FREELANCER_API, params=params)
                resp.raise_for_status()
                data = resp.json()
            except httpx.HTTPError as e:
                logger.warning(f"Freelancer API error: {e}")
                return []
            except Exception as e:
                logger.error(f"Freelancer unexpected error: {e}", exc_info=True)
                return []

        projects = data.get("result", {}).get("projects", [])
        results: list[CollectedPost] = []

        for project in projects[:limit]:
            pid = str(project.get("id", ""))
            if pid in self._seen_ids:
                continue
            self._seen_ids.add(pid)
            post = self._parse_project(project, community)
            if post is None:
                continue
            results.append(post)

        logger.info(
            f"Freelancer/{identifier}: {len(results)} projects collected "
            f"(out of {len(projects)} fetched)"
        )
        return results

    def _build_params(self, identifier: str, limit: int) -> tuple[dict | None, str]:
        """Build API params and community string from identifier.

        Returns (params, community) or (None, "") on invalid identifier.
        """
        base_params = {
            "compact": "false",
            "limit": min(limit, 50),
            "full_description": "true",
            "job_details": "true",
        }

        if identifier.startswith("category:"):
            group_name = identifier[len("category:"):]
            job_ids = CATEGORY_GROUPS.get(group_name)
            if job_ids is None:
                logger.warning(f"Unknown Freelancer category group: {group_name}")
                return None, ""
            base_params["jobs[]"] = job_ids
            return base_params, f"freelancer/{identifier}"

        if identifier.startswith("search:"):
            keyword = identifier[len("search:"):]
            base_params["query"] = keyword
            base_params["jobs[]"] = CATEGORY_GROUPS["all_tech"]
            return base_params, f"freelancer/{identifier}"

        logger.warning(f"Unknown Freelancer identifier: {identifier}")
        return None, ""

    def _parse_project(self, project: dict, community: str) -> CollectedPost | None:
        """Parse a single Freelancer project into a CollectedPost, or None if filtered out."""
        title = project.get("title", "")
        description = project.get("description", "") or project.get("preview_description", "")

        if self._filter and not self._filter.should_keep(f"{title} {description}"):
            return None

        # Budget
        budget = project.get("budget", {})
        budget_min = budget.get("minimum", 0) or 0
        budget_max = budget.get("maximum", 0) or 0
        currency = project.get("currency", {})
        currency_code = currency.get("code", "USD")
        exchange_rate = currency.get("exchange_rate", 1.0) or 1.0

        budget_max_usd = int(budget_max * exchange_rate)

        # Budget floor filter
        if budget_max_usd < MIN_BUDGET_USD:
            return None

        budget_str = ""
        if budget_min or budget_max:
            sign = currency.get("sign", "$")
            budget_str = f"{sign}{budget_min:,.0f}-{sign}{budget_max:,.0f} {currency_code}"

        # Skills
        jobs = project.get("jobs", [])
        skills = [j.get("name", "") for j in jobs if j.get("name")]

        # Score: budget + demand signal from bid count
        bid_count = project.get("bid_stats", {}).get("bid_count", 0)
        score = budget_max_usd + bid_count * 10

        # Timestamp & URL
        posted_at = project.get("time_submitted", time.time())
        seo_url = project.get("seo_url", "")
        project_url = f"https://www.freelancer.com/projects/{seo_url}" if seo_url else ""

        return CollectedPost(
            source="freelancer",
            source_id=f"freelancer_{project.get('id', 0)}",
            community=community,
            language="en",
            title=title,
            content=description,
            top_comments=[],
            url=project_url,
            score=score,
            num_comments=bid_count,
            author="",
            posted_at=posted_at,
            metadata_extra={
                "budget": budget_str,
                "budget_min": budget_min,
                "budget_max": budget_max,
                "budget_max_usd": budget_max_usd,
                "currency": currency_code,
                "skills": skills,
                "bid_count": bid_count,
            },
        )
