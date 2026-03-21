# Freelancer Collector Optimization Design

**Date**: 2026-03-05
**Status**: Approved

## Problem

The Freelancer collector's `search:keyword` mode has ~50% noise rate — queries like "saas tool" return steel tower designs, restaurant videos, and fitness reels. The KeywordFilter (designed for forums) is ineffective on project postings, so all noise flows to Stage 1 LLM, wasting tokens.

## Solution

Leverage the Freelancer API's `jobs[]` parameter to filter by curated tech skill categories at the collection layer, plus client-side budget filtering and improved scoring.

## Design

### 1. Category Groups

Three predefined groups of Freelancer job/skill IDs:

**`software_dev`** (34 categories, ~1868 active projects):
Core software: Software Development, Python, JavaScript, TypeScript, React, Vue, Angular, Next.js, Node.js, Express, Django, Flask, FastAPI, Full Stack, Backend, Frontend, Web Dev, Mobile App Dev, iOS, Android, Flutter, React Native, API, API Development, API Integration, RESTful API, GraphQL, Microservices, SaaS, Plugin, WordPress Plugin, Google Chrome, Software Architecture, Software Engineering.

**`ai_ml`** (17 categories, ~630 active projects):
AI/ML: Artificial Intelligence, Machine Learning, Deep Learning, AI Development, AI Agents, LLMs, LLM Integration, LLM Prompt Engineering, ChatGPT AI Integration, AI Chatbot Development, Chatbot, Bot Development, AI Model Development, NLP, Data Science, Data Engineer, Data Analysis.

**`infra_extended`** (25 categories, ~626 active projects):
Infrastructure & extended tech: Docker, Kubernetes, DevOps, Cloud Computing, GCP, Azure, AWS Lambda, PostgreSQL, MongoDB, Redis, Database Development, Database Programming, Blockchain, Smart Contracts, IoT, Embedded Software, Automation, Process Automation, RPA, Web Scraping, Computer Security, Penetration Testing, Web Security, Game Development.

**`all_tech`** = union of all three (76 categories, ~2468 active projects).

### 2. Identifier Modes

**`category:{group_name}`** — New mode. Fetches active projects filtered by the group's job IDs. No keyword query.

```
category:software_dev  → params: jobs[]=[34 IDs], limit=30
category:ai_ml         → params: jobs[]=[17 IDs], limit=30
category:all_tech      → params: jobs[]=[76 IDs], limit=30
```

**`search:{keyword}`** — Existing mode, improved. Now automatically appends `all_tech` job IDs to constrain results to tech projects.

```
search:chrome extension → params: query="chrome extension", jobs[]=[76 IDs], limit=20
```

### 3. Client-Side Budget Filter

After fetching, discard projects where `budget_max * exchange_rate < 50` (USD). This removes micro-tasks ($2-$8) that are noise for opportunity discovery.

### 4. Score Improvement

Current: `score = budget_max_usd`
New: `score = budget_max_usd + bid_count * 10`

Rationale: High bid count indicates strong demand, which is a valuable signal even on lower-budget projects.

### 5. Seed Data Sources (Updated)

```python
FREELANCER_SOURCES = [
    {"platform": "freelancer", "name": "Freelancer AI/ML Demand",
     "identifier": "category:ai_ml", "tier": 1, "config": {"hot_limit": 30}},
    {"platform": "freelancer", "name": "Freelancer Software Demand",
     "identifier": "category:software_dev", "tier": 1, "config": {"hot_limit": 30}},
    {"platform": "freelancer", "name": "Freelancer Chrome Extension",
     "identifier": "search:chrome extension", "tier": 2, "config": {"hot_limit": 20}},
]
```

### 6. Deduplication

Within a single `collect()` call, no duplicates are possible (single API request). Cross-source dedup is handled by the pipeline layer via `source_id` uniqueness.

## Changes Required

1. **`freelancer_collector.py`**: Add category group constants, `category:` mode, `jobs[]` injection for `search:` mode, budget filter, new score formula.
2. **`seed.py`**: Update `FREELANCER_SOURCES` with new identifier format.
3. **`test_freelancer_collector.py`**: Add tests for category mode, budget filter, score calculation.

## Not Changing

- Base collector interface (`CollectedPost` schema unchanged)
- Pipeline factory wiring (still `FreelancerCollector(keyword_filter=en_filter)`)
- KeywordFilter still applied as secondary defense (no harm, may catch edge cases)
