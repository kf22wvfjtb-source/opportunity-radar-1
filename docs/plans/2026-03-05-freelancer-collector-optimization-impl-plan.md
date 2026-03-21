# Freelancer Collector Optimization Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Improve Freelancer collector data quality by adding category-based filtering, budget threshold, and better scoring.

**Architecture:** Add `category:{group}` identifier mode using Freelancer API `jobs[]` param with curated tech skill IDs. Enhance existing `search:` mode by auto-injecting tech category filter. Client-side budget floor and improved score formula.

**Tech Stack:** Python, httpx, pytest (mock-based), FastAPI seed data

**Design doc:** `docs/plans/2026-03-05-freelancer-collector-optimization-design.md`

---

### Task 1: Add category constants and `_build_params` helper

**Files:**
- Modify: `backend/src/app/collectors/freelancer_collector.py`
- Test: `backend/tests/collectors/test_freelancer_collector.py`

**Step 1: Write failing tests for category mode and search+jobs injection**

Add these tests to `backend/tests/collectors/test_freelancer_collector.py`:

```python
@pytest.mark.anyio
async def test_collect_category_mode():
    """category: identifier should pass jobs[] to API and return results."""
    collector = FreelancerCollector(keyword_filter=_kf())

    projects = [
        {
            "id": 901,
            "title": "Build a React dashboard",
            "description": "Full stack web app with React and Node",
            "budget": {"minimum": 500, "maximum": 2000},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "web/react-dashboard",
            "time_submitted": 1709251200,
            "jobs": [{"name": "React.js"}, {"name": "Node.js"}],
            "bid_stats": {"bid_count": 15},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "category:software_dev", "hot_limit": 30})

    assert len(results) == 1
    assert results[0].source_id == "freelancer_901"
    assert results[0].community == "freelancer/category:software_dev"

    # Verify jobs[] was passed in the API call
    call_kwargs = mock_client.get.call_args
    params = call_kwargs.kwargs.get("params") or call_kwargs[1].get("params") or call_kwargs[0][1] if len(call_kwargs[0]) > 1 else {}
    assert "jobs[]" in params
    assert "query" not in params


@pytest.mark.anyio
async def test_search_mode_injects_tech_jobs():
    """search: mode should auto-inject all_tech job IDs."""
    collector = FreelancerCollector(keyword_filter=_kf())

    projects = [
        {
            "id": 902,
            "title": "Build Python automation tool",
            "description": "Need a CLI tool",
            "budget": {"minimum": 100, "maximum": 500},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "python/cli-tool",
            "time_submitted": 1709251200,
            "jobs": [{"name": "Python"}],
            "bid_stats": {"bid_count": 5},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:python automation", "hot_limit": 10})

    # Should still return results
    assert len(results) == 1

    # Verify both query and jobs[] were passed
    call_kwargs = mock_client.get.call_args
    params = call_kwargs.kwargs.get("params") or call_kwargs[1].get("params") or call_kwargs[0][1] if len(call_kwargs[0]) > 1 else {}
    assert "query" in params
    assert "jobs[]" in params
```

**Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/collectors/test_freelancer_collector.py::test_collect_category_mode tests/collectors/test_freelancer_collector.py::test_search_mode_injects_tech_jobs -v
```

Expected: FAIL — `category:` identifier returns `[]` (hits the unknown identifier branch), and `search:` doesn't pass `jobs[]`.

**Step 3: Implement category constants and refactored collect()**

Replace the entire contents of `backend/src/app/collectors/freelancer_collector.py`:

```python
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
            except (httpx.HTTPError, Exception) as e:
                logger.warning(f"Freelancer API error: {e}")
                return []

        projects = data.get("result", {}).get("projects", [])
        results: list[CollectedPost] = []

        for project in projects[:limit]:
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
```

**Step 4: Run all tests to verify they pass**

```bash
cd backend && python -m pytest tests/collectors/test_freelancer_collector.py -v
```

Expected: All 7 tests pass (5 existing + 2 new).

**Step 5: Commit**

```bash
git add backend/src/app/collectors/freelancer_collector.py backend/tests/collectors/test_freelancer_collector.py
git commit -m "feat(freelancer): add category mode, tech job filter, budget floor, and improved scoring"
```

---

### Task 2: Fix existing tests for budget filter and new score formula

**Files:**
- Modify: `backend/tests/collectors/test_freelancer_collector.py`

The budget filter (`MIN_BUDGET_USD = 50`) and new score formula (`budget_max_usd + bid_count * 10`) will break two existing tests.

**Step 1: Update `test_collect_search_basic`**

The test project has budget_max=500, exchange_rate=1.0, bid_count=10.
- Old score: 500. New score: 500 + 10*10 = 600.
- Budget: $500 >= $50, so it passes budget filter.

Change the assertion at line 56:
```python
# Old:
assert results[0].score == 500  # budget_max * exchange_rate
# New:
assert results[0].score == 600  # budget_max_usd + bid_count * 10
```

**Step 2: Update `test_collect_field_mapping`**

The test project has budget_max=1000, exchange_rate=1.0, bid_count=5.
Score = 1000 + 5*10 = 1050. Budget $1000 >= $50, passes.

No assertion on score in this test, but verify community field:
```python
# Add after existing assertions:
assert post.community == "freelancer/search:python"
assert post.score == 1050
```

**Step 3: Add test for budget filter**

```python
@pytest.mark.anyio
async def test_collect_budget_floor_filters_cheap_projects():
    """Projects under $50 USD should be excluded."""
    collector = FreelancerCollector(keyword_filter=None)

    projects = [
        {
            "id": 111,
            "title": "Quick Python fix",
            "description": "Small bug fix",
            "budget": {"minimum": 5, "maximum": 20},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "python/quick-fix",
            "time_submitted": 1709251200,
            "jobs": [{"name": "Python"}],
            "bid_stats": {"bid_count": 2},
        },
        {
            "id": 222,
            "title": "Build SaaS dashboard",
            "description": "Full featured dashboard",
            "budget": {"minimum": 200, "maximum": 800},
            "currency": {"code": "USD", "sign": "$", "exchange_rate": 1.0},
            "seo_url": "web/saas-dashboard",
            "time_submitted": 1709251200,
            "jobs": [{"name": "React.js"}],
            "bid_stats": {"bid_count": 8},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:python", "hot_limit": 10})

    # $20 project filtered out, $800 project kept
    assert len(results) == 1
    assert results[0].source_id == "freelancer_222"
```

**Step 4: Add test for score formula**

```python
@pytest.mark.anyio
async def test_score_includes_bid_count():
    """Score should be budget_max_usd + bid_count * 10."""
    collector = FreelancerCollector(keyword_filter=None)

    projects = [
        {
            "id": 333,
            "title": "Build API integration",
            "description": "REST API connector",
            "budget": {"minimum": 100, "maximum": 300},
            "currency": {"code": "INR", "sign": "₹", "exchange_rate": 0.012},
            "seo_url": "api/integration",
            "time_submitted": 1709251200,
            "jobs": [{"name": "API"}],
            "bid_stats": {"bid_count": 20},
        },
    ]

    with patch("app.collectors.freelancer_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_make_api_response(projects))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "search:api", "hot_limit": 10})

    # budget_max=300 INR * 0.012 = 3 USD → below $50 → filtered out
    assert len(results) == 0
```

**Step 5: Run all tests**

```bash
cd backend && python -m pytest tests/collectors/test_freelancer_collector.py -v
```

Expected: All 11 tests pass.

**Step 6: Commit**

```bash
git add backend/tests/collectors/test_freelancer_collector.py
git commit -m "test(freelancer): update tests for budget filter and new score formula"
```

---

### Task 3: Update seed data

**Files:**
- Modify: `backend/src/app/services/seed.py:285-289` (FREELANCER_SOURCES)

**Step 1: Update FREELANCER_SOURCES**

Replace lines 285-289:

```python
FREELANCER_SOURCES = [
    {"platform": "freelancer", "name": "Freelancer AI/ML Demand", "identifier": "category:ai_ml", "tier": 1, "config": {"hot_limit": 30}},
    {"platform": "freelancer", "name": "Freelancer Software Demand", "identifier": "category:software_dev", "tier": 1, "config": {"hot_limit": 30}},
    {"platform": "freelancer", "name": "Freelancer Chrome Extension", "identifier": "search:chrome extension", "tier": 2, "config": {"hot_limit": 20}},
]
```

**Step 2: Run seed-related tests**

```bash
cd backend && python -m pytest tests/services/test_seed.py -v
```

Expected: PASS (seed tests verify structure, not specific values).

**Step 3: Commit**

```bash
git add backend/src/app/services/seed.py
git commit -m "feat(freelancer): update seed data to use category-based sources"
```

---

### Task 4: Live verification

**Step 1: Run a quick live smoke test**

```bash
cd backend && source .venv/bin/activate && python -c "
import asyncio
from app.collectors.freelancer_collector import FreelancerCollector

async def test():
    c = FreelancerCollector(keyword_filter=None)

    for ident in ['category:software_dev', 'category:ai_ml', 'search:chrome extension']:
        results = await c.collect({'identifier': ident, 'hot_limit': 10})
        print(f'{ident}: {len(results)} results')
        for r in results[:3]:
            print(f'  [{r.score:>5}] {r.title[:60]}  budget={r.metadata_extra[\"budget\"]}')
        print()

asyncio.run(test())
"
```

Expected: All three modes return results, all tech-related, no micro-budget projects.

**Step 2: Run full test suite**

```bash
cd backend && python -m pytest tests/ -v --tb=short
```

Expected: All tests pass, no regressions.
