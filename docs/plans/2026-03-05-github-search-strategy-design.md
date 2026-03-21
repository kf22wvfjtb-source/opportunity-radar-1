# GitHub Search Strategy Redesign

Date: 2026-03-05

## Problem

Current GitHub collector uses only 3 narrow phrase-matching queries against the Issues Search API, producing ~110 issues per run. This misses the vast majority of opportunity signals because:

1. Precise phrase matching ("someone should build") only catches users who use those exact words
2. Only 1 of 4 GitHub data sources is used (Issues search only, no Discussions/Trending/Repo monitoring)
3. `fetch_comments` is off by default, losing the most valuable pain-point signals
4. `min_reactions=0` lets zero-engagement noise through
5. Several entire signal categories are missing (workarounds, abandoned tools, integration gaps)

## Design: 4 Data Sources x 8 Signal Types

### Architecture

```
┌─────────────────────────────────────────────────────┐
│                  GitHub Collector                     │
├──────────────┬──────────────┬────────────┬───────────┤
│ Issues Search│ Discussions  │ Repo Issues│ Trending  │
│ (REST)       │ (GraphQL)    │ (REST)     │ (REST)    │
│ 全平台 issue  │ 项目内讨论    │ 热门项目    │ 新兴热门库 │
├──────────────┴──────────────┴────────────┴───────────┤
│  8 signal types: demand_gap / alternative /           │
│  workaround / abandoned / integration / feature_gap / │
│  unresolved_pain / trending                           │
└─────────────────────────────────────────────────────┘
```

### Data Source 1: Issues Global Search (REST)

API: `GET /search/issues`, sorted by `reactions`.

#### Signal Type 1: Demand Gap — "want but doesn't exist" (min_reactions=0)

Phrases are high-precision, so reaction threshold is zero.

```python
DEMAND_GAP_QUERIES = [
    '"someone should build" OR "someone should make" OR "someone should create" is:issue is:open',
    '"can someone build" OR "can someone make" OR "can someone create" is:issue is:open',
    '"there should be" OR "if only there was" OR "if only there were" is:issue is:open',
    '"wish there was" OR "wish there were" OR "would love a" OR "would love to have" is:issue is:open',
    '"it would be nice" OR "it would be great" OR "it would be awesome" is:issue is:open',
    '"dream feature" OR "killer feature" OR "missing feature" OR "sorely needed" is:issue is:open',
    '"looking for a tool" OR "looking for a library" OR "looking for a solution" is:issue is:open',
    '"is there a tool" OR "is there a library" OR "is there a way" is:issue is:open',
    '"any tool for" OR "any solution for" OR "any library for" OR "recommend a tool" is:issue is:open',
    '"can\'t find a good" OR "can\'t find any" OR "no good solution" OR "nothing works" is:issue is:open',
    '"been searching for" OR "been looking for" OR "does anyone know of" is:issue is:open',
    '"I need a" OR "we need a" OR "badly need" OR "desperately need" is:issue is:open',
    '"why is there no" OR "why isn\'t there" OR "why doesn\'t" is:issue is:open',
    '"would pay for" OR "would pay to" OR "shut up and take my money" OR "take my money" is:issue is:open',
    '"worth paying" OR "willing to pay" OR "happy to pay" is:issue is:open',
]
# hot_limit=60, min_reactions=0
```

#### Signal Type 2: Alternative Demand — "current tools are bad" (min_reactions=2)

```python
ALTERNATIVE_QUERIES = [
    '"alternative to" OR "replacement for" OR "instead of" OR "migrate from" is:issue is:open',
    '"moved away from" OR "switching from" OR "ditched" OR "dropped" is:issue is:open',
    '"better than" OR "compared to" OR "X vs Y" is:issue is:open reactions:>3',
    '"too expensive" OR "too slow" OR "too complex" OR "too bloated" is:issue is:open',
    '"frustrated with" OR "fed up with" OR "tired of" OR "hate using" is:issue is:open',
    '"horrible experience" OR "terrible experience" OR "nightmare" OR "waste of time" is:issue is:open',
    '"deal breaker" OR "showstopper" OR "unusable" OR "broken workflow" is:issue is:open',
]
# hot_limit=50, min_reactions=2
```

#### Signal Type 3: Workaround Signals — "using temp solutions" (min_reactions=2)

```python
WORKAROUND_QUERIES = [
    '"as a workaround" OR "my workaround" OR "current workaround" OR "ugly workaround" is:issue is:open',
    '"hack around" OR "monkey patch" OR "band-aid" OR "temporary fix" is:issue is:open',
    '"I ended up writing" OR "I ended up building" OR "had to write my own" is:issue is:open',
    '"manually doing" OR "manual process" OR "manually run" OR "manually copy" is:issue is:open',
]
# hot_limit=40, min_reactions=2
```

#### Signal Type 4: Abandoned/Dead Tools — "need replacements" (min_reactions=3)

```python
ABANDONED_QUERIES = [
    '"is deprecated" OR "is abandoned" OR "is unmaintained" OR "no longer maintained" is:issue is:open',
    '"project is dead" OR "repo is dead" OR "seems dead" OR "not maintained" is:issue is:open',
    '"looking for replacement" OR "need to migrate" OR "forced to switch" is:issue is:open',
]
# hot_limit=40, min_reactions=3
```

#### Signal Type 5: Integration/Automation Gap (min_reactions=3)

```python
INTEGRATION_QUERIES = [
    '"doesn\'t integrate" OR "no integration" OR "integrate with" OR "connect to" is:issue is:open reactions:>3',
    '"automate" OR "automation" OR "repetitive task" OR "tedious process" is:issue is:open reactions:>5',
]
# hot_limit=40, min_reactions=3
```

#### Signal Type 6: Feature Gap — high-vote label-based (min_reactions=5)

```python
FEATURE_GAP_QUERIES = [
    'label:feature-request is:issue is:open reactions:>5',
    'label:"feature request" is:issue is:open reactions:>5',
    'label:enhancement is:issue is:open reactions:>10',
    'label:proposal is:issue is:open reactions:>5',
    'label:suggestion is:issue is:open reactions:>5',
    'label:idea is:issue is:open reactions:>5',
    'label:rfc is:issue is:open reactions:>5',
    'label:"help wanted" is:issue is:open reactions:>3',
]
# hot_limit=80, min_reactions=5
```

#### Signal Type 7: Unresolved Pain — long-standing, high-engagement, unassigned (min_reactions=10)

```python
UNRESOLVED_QUERIES = [
    'is:issue is:open reactions:>20 no:assignee',
    'is:issue is:open comments:>30 no:assignee reactions:>5',
    'is:issue is:open interactions:>50',
]
# hot_limit=60, min_reactions=10
```

#### Signal Type 8: Trending Issues — recent burst of demand (min_reactions=3)

```python
# {recent_30d} and {recent_7d} are computed dynamically
TRENDING_ISSUE_QUERIES = [
    'is:issue is:open created:>{recent_30d} reactions:>5',
    'is:issue is:open updated:>{recent_7d} reactions:>15',
    'is:issue is:open label:enhancement created:>{recent_30d} reactions:>3',
]
# hot_limit=60, min_reactions=3
```

### Data Source 2: GitHub Discussions (GraphQL, new)

API: GraphQL `search(type: DISCUSSION)`. Discussions are forum-like threads inside repos — many projects use them for feature requests, RFCs, and Q&A.

```python
DISCUSSION_QUERIES = [
    # Demand gap
    '"wish there was" OR "looking for" OR "anyone know of" is:open type:discussion',
    '"someone should build" OR "can someone make" OR "is there a tool" is:open type:discussion',
    '"I need" OR "we need" OR "badly need" OR "no good solution" is:open type:discussion',
    # Alternatives
    '"alternative to" OR "replacement for" OR "switching from" is:open type:discussion',
    '"too slow" OR "too expensive" OR "too complex" OR "frustrated" is:open type:discussion',
    # Feature discussions
    '"feature request" OR "proposal" OR "would be nice" is:open type:discussion',
    '"it would be great" OR "it would be awesome" OR "dream feature" is:open type:discussion',
    # Pain & workaround
    '"pain point" OR "workaround" OR "hack around" OR "ugly solution" is:open type:discussion',
    '"struggling with" OR "can\'t figure out" OR "spent hours" is:open type:discussion',
    # Unanswered questions (no existing solution)
    '"how do I" OR "how to" OR "is it possible" is:unanswered type:discussion reactions:>3',
]
# limit=40 each
```

### Data Source 3: Specific Repo Issues (REST, existing code unused)

Monitor high-star projects' feature requests. Each repo uses `type: "repo_issues"` with label filter.

```python
MONITORED_REPOS = [
    # Frontend
    {"identifier": "vercel/next.js", "labels": "enhancement,feature request"},
    {"identifier": "facebook/react", "labels": "Type: Enhancement"},
    {"identifier": "sveltejs/svelte", "labels": "feature request"},
    # Backend
    {"identifier": "tiangolo/fastapi", "labels": "feature"},
    {"identifier": "golang/go", "labels": "FeatureRequest,Proposal"},
    # DevOps / Infra
    {"identifier": "docker/compose", "labels": "enhancement"},
    {"identifier": "kubernetes/kubernetes", "labels": "kind/feature"},
    # Developer tools
    {"identifier": "microsoft/vscode", "labels": "feature-request"},
    {"identifier": "neovim/neovim", "labels": "enhancement"},
    # AI / ML
    {"identifier": "langchain-ai/langchain", "labels": "enhancement"},
    {"identifier": "ollama/ollama", "labels": "feature request"},
    # Database
    {"identifier": "supabase/supabase", "labels": "enhancement"},
]
# hot_limit=30 each, state=open, sort=reactions
```

### Data Source 4: Trending Repos (REST, new)

No official trending API. Use `/search/repositories` to approximate.

```python
TRENDING_REPO_QUERIES = [
    # Fast-growing new projects
    'created:>{recent_30d} stars:>100',
    'created:>{recent_7d} stars:>50',
    # Projects self-describing as alternatives
    'topic:alternative stars:>50',
    'topic:replacement stars:>50',
    # Dev tools
    '"developer tool" OR "dev tool" OR "CLI tool" created:>{recent_30d} stars:>30',
]
# limit=30 each
```

Trending repos produce `CollectedPost` with `github_item_type: "trending_repo"`, content = repo description + README excerpt.

## Collector Changes

| Change | Detail |
|--------|--------|
| New GraphQL client | For Discussions search, reuse same token |
| New trending search | `/search/repositories`, produces `github_item_type: "trending_repo"` |
| `signal_type` metadata | Each result tagged in `metadata_extra` with signal origin |
| Deduplication | Cross-query dedup by `node_id` before returning |
| `fetch_comments` default ON | Pull 5 comments per issue by default |
| `min_reactions` tiered | 0 for precise phrases, 2-10 for behavior queries |
| Body truncation 1500→3000 | Preserve more context |
| Clean dead code | Remove redundant `comments_url` construction (lines 229-237) |

## Quality Control Layers

| Layer | Mechanism | Purpose |
|-------|-----------|---------|
| API query | `reactions:>N` threshold | Ensure real community engagement |
| API query | `is:issue is:open` | Exclude PRs and closed items |
| API query | `created:>` time constraint | Auto-injected for freshness |
| Collector | `min_reactions` per signal type | Tiered secondary filter |
| Collector | `node_id` dedup | Remove cross-query duplicates |
| Collector | KeywordFilter negative | Remove hiring/job noise |
| Pipeline | Stage 1 LLM | Final semantic pain-point judgment |

## API Budget

| Source | Queries | Est. API calls | Est. results |
|--------|---------|---------------|-------------|
| Issues - demand gap | 15 | ~25 | ~400 |
| Issues - alternatives | 7 | ~12 | ~150 |
| Issues - workaround | 4 | ~6 | ~80 |
| Issues - abandoned | 3 | ~5 | ~50 |
| Issues - integration | 2 | ~3 | ~40 |
| Issues - feature gap | 8 | ~15 | ~300 |
| Issues - unresolved | 3 | ~5 | ~80 |
| Issues - trending | 3 | ~5 | ~80 |
| Discussions | 10 | ~10 (GraphQL) | ~200 |
| Repo Issues | 12 repos | ~24 | ~150 |
| Trending Repos | 5 | ~5 | ~100 |
| Comment fetching | - | ~300 | - |
| **Total** | **72 queries** | **~415** | **~800-1000 (after dedup)** |

GitHub rate limit with token: 5000 REST req/hr + 5000 GraphQL points/hr. Budget usage: ~8%.

## Seed Config Structure

Each query becomes an independent source entry with `signal_type` tag for tracking which query types produce the highest-quality results:

```python
{"platform": "github", "name": "GH Demand Gap - Build Requests",
 "identifier": '"someone should build" OR "someone should make" ...',
 "tier": 1, "config": {"hot_limit": 60, "type": "search", "min_reactions": 0,
                        "fetch_comments": True, "max_comments_per_issue": 5,
                        "signal_type": "demand_gap"}}
```

Discussion and trending sources use `type: "discussion"` and `type: "trending"` respectively.
