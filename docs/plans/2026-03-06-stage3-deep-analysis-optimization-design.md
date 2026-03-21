# Stage 3 Deep Analysis Optimization - Design Document

> Date: 2026-03-06
> Status: Approved
> Branch: feat/stage3-deep-analysis-v2
> Research: [stage3-deep-analysis-research.md](./2026-03-06-stage3-deep-analysis-research.md)

## Problem Statement

Current Stage 3 uses a single monolithic LLM call to generate 30+ fields per opportunity. This produces:
- **Shallow analysis**: one prompt doing too many tasks
- **Hallucinated data**: competitors, pricing, market size fabricated by LLM
- **Uncalibrated scoring**: 5 subjective scores with no data anchoring
- **Unverified quotes**: user_voices generated then post-hoc fuzzy-matched
- **Redundant data**: LLM guesses demand_evidence when real data_signals already exist
- **No differentiation**: core_match and discovery opportunities get identical analysis

## Solution: Three-Step Analysis with Web Search

### Architecture

```
Cluster + Posts
      |
      v
+-----------------------------+
|  Step 1: Evidence Extraction |  fast model, no web search
|  Constrained extraction only |  ~1 LLM call per cluster
+-------------+---------------+
              | structured evidence bundle
              v
+-----------------------------+
|  Step 2: Market Research     |  standard model + web_search tool
|  Task-driven web search      |  Qwen Responses API web_search
|  Two tiers: deep / basic     |  ~1 LLM call per cluster (with search)
+-------------+---------------+
              | verified competitors + market intelligence
              v
+-----------------------------+
|  Step 3: Deep Synthesis      |  standard model, no web search
|  Evidence + Market + Signals  |  ~1 LLM call per cluster
|  + User Profile              |
|  7-dimension scoring         |
|  Effectuation-based actions  |
+-----------------------------+
```

Total: 3 LLM calls per cluster (up from 1). Step 1 uses fast model, so cost increase is moderate.

### Tiering Strategy

```
All clusters from Stage 2
  |
  +-- Top 25 (by quick_score) --> Full 3-step analysis
  |     |
  |     +-- Top 5 (by research_priority) --> Step 2: deep research (6 tasks, cap 15)
  |     +-- Remaining 20                 --> Step 2: basic research (4 tasks, cap 8)
  |     |
  |     +-- ALL 25: identical Step 1 and Step 3 (no tiering at synthesis level)
  |
  +-- Below top 25 --> Skeleton (title + summary + rough score only)
```

research_priority = quick_score * 0.5 + match_score * 10 * 0.5

Step 3 is uniform for all 25 analyzed clusters — no differentiation by search tier.
The only variation in Step 3 is the relevance_type directive (core_match / adjacent / discovery),
which changes the analysis angle, not the analysis depth.

### Concurrency

- Step 1: all clusters concurrently (semaphore=10, fast model)
- Step 2: all clusters concurrently (semaphore=5, includes web search latency)
- Step 3: all clusters concurrently (semaphore=5, standard model)
- Steps are sequential per cluster but clusters run in parallel

### Degradation

- Step 2 web_search fails → use Step 1 mentioned_tools as-is, mark competitors as "unverified"
- Step 1 fails → fall back to current single-call approach for that cluster
- Step 3 fails → skeleton dict with basic info from Step 1/2

---

## Step 1: Evidence Extraction

**Model**: fast (qwen3.5-flash)
**Purpose**: Extract factual information from cluster posts. Constrained extraction only — no invention, no analysis.

### Input Improvements

| Field | Current | New |
|-------|---------|-----|
| Post content | 500 chars | **1500 chars** |
| Comment body | 300 chars | **500 chars** |
| Comments per post | 5 | **8** |

### Prompt Constraints

```
HARD RULES:
- ONLY extract information explicitly present in the posts above
- user_quotes must be EXACT text — no paraphrasing, no fabrication
- mentioned_tools must be real product/tool names from posts, not generic categories
- If no evidence exists for a field, return an empty array []
- Do NOT infer, speculate, or add context beyond what's written
```

### Output Schema

```json
{
  "pain_points": [
    {
      "description": "Specific pain point description",
      "severity": "blocking | painful | annoying | mild",
      "affected_users": "Who experiences this",
      "source_posts": [0, 2]
    }
  ],
  "user_quotes": [
    {
      "quote": "Exact text from post or comment",
      "post_index": 0,
      "speaker_context": "frontend dev, 3 years experience"
    }
  ],
  "mentioned_tools": [
    {
      "name": "Tool X",
      "sentiment": "negative | positive | neutral | mixed",
      "mentioned_in": [1, 3],
      "what_users_say": "Specific complaints or praises"
    }
  ],
  "workarounds": ["What users currently do to solve the problem"],
  "pay_signals": ["Any mention of willingness to pay, budget, pricing"],
  "target_user_hints": ["User type descriptions from posts"],
  "solution_requests": ["Descriptions of ideal solutions users want"],
  "urls_shared": [
    { "url": "https://...", "context": "What the sharer said about it", "post_index": 1 }
  ],
  "scale_indicators": [
    { "evidence": "I do this 10 times a day", "post_index": 0 }
  ],
  "use_cases": ["Specific usage scenario descriptions"]
}
```

### Output Routing

| Step 1 Field | Consumed By |
|---|---|
| `mentioned_tools` | Step 2 as search starting points |
| `urls_shared` | Step 2 as research leads |
| `user_quotes` | Step 3 directly (replaces LLM-generated user_voices) |
| `pain_points` | Step 3 pain analysis + scoring anchor |
| `pay_signals` | Step 3 monetization assessment + scoring anchor |
| `solution_requests` | Step 3 MVP scoping |
| `scale_indicators` | Step 3 market scoring anchor |
| `workarounds` | Step 3 competitive gap analysis |
| `use_cases` | Step 3 target user definition |

---

## Step 2: Market Research

**Model**: standard (qwen-plus) + Qwen web_search tool
**Purpose**: Verify and enrich Step 1 evidence with real web data. Task-driven search.
**Cost**: web_search at 4 yuan/1000 calls

### Two-Tier Search Strategy

Tier determined by composite research priority score:

```python
research_priority = quick_score * 0.5 + match_score * 10 * 0.5
```

| Tier | Condition | Research Tasks | Search Cap |
|------|-----------|---------------|------------|
| **Deep** | Top 5 by research_priority | 6 task categories | 15 |
| **Basic** | All others | 4 core task categories | 8 |

### Research Tasks

**Basic tier (all clusters):**

```
Required research tasks:
1. Verify each mentioned tool: real name, URL, current pricing, status
   Tools to verify: {mentioned_tools from Step 1}
2. Find 1-2 additional competitors not mentioned in posts
3. Confirm typical pricing range and business models in this space
4. Search for recent developments in this space (past 6 months:
   product launches, funding, acquisitions, technology changes)

Complete all tasks. Search limit: 8.
```

**Deep tier (top clusters, adds to basic):**

```
Additional research tasks:
5. Find competitor comparison articles or user reviews
6. Search for open source solutions and technical building blocks
7. Search for industry trend analysis or market reports
8. Search for paying user case studies or community pricing discussions

Complete all tasks. Search limit: 15.
```

### Output Schema

```json
{
  "competitors": [
    {
      "name": "Tool X",
      "url": "https://...",
      "description": "One sentence",
      "pricing": "Free | $10/mo | Open Source",
      "strengths": "What it does well",
      "weaknesses": "Gaps or user complaints",
      "source": "mentioned_in_posts | found_via_search",
      "confidence": "high | medium | low"
    }
  ],
  "open_source_options": [
    { "name": "...", "url": "...", "description": "..." }
  ],
  "pricing_landscape": "Typical pricing range and models for products in this space",
  "market_context": "2-3 sentences summarizing the current state of this space",
  "timing_signals": {
    "recent_developments": "Recent launches, funding, acquisitions (or 'None found')",
    "technology_enablers": "Recent tech changes making this opportunity more viable",
    "market_readiness": "early | emerging | growing | mature | declining"
  },
  "monetization_evidence": {
    "paying_user_signals": "Paying user cases or discussions found via search",
    "common_business_models": "Common monetization approaches in this space",
    "price_sensitivity": "User price sensitivity signals"
  },
  "research_notes": "Other valuable findings"
}
```

### Web Search Integration

Current `LLMProvider.analyze()` accepts `**kwargs`. Qwen's DashScope API supports web_search.
Implementation options (to verify during implementation):
- Option 1: `extra_body={"enable_search": True}` (DashScope chat completions)
- Option 2: Responses API with `tools=[{"type": "web_search"}]`
- Option 3: New method on LLMProvider for search-enabled calls

### Degradation

If web_search call fails (timeout, rate limit, API error):
- Use Step 1's mentioned_tools as-is
- All competitors marked `confidence: "unverified"`
- Step 3 prompt adds: "Competitor data is unverified. Note this in your analysis."

### Cost Estimate

| Tier | Avg Searches | Clusters | Total Searches | Cost |
|------|-------------|----------|---------------|------|
| Deep | ~10 | 5 | ~50 | 0.20 yuan |
| Basic | ~5.5 | 20 | ~110 | 0.44 yuan |
| **Total** | | 25 | **~160** | **0.64 yuan** |

---

## Step 3: Deep Synthesis

**Model**: standard (qwen-plus)
**Purpose**: Synthesize all evidence into a comprehensive scored analysis with actionable recommendations.

### What Step 3 Does (and Does NOT Do)

**Does:**
- Synthesize Step 1 pain_points into coherent pain_description
- Interpret Step 2 market data into market_assessment
- Analyze competitive gaps from verified competitor data
- Assess technical feasibility (primary LLM judgment area)
- Design action plan using effectuation framework
- Score across 7 dimensions with chain-of-thought reasoning
- Frame analysis differently based on relevance_type

**Does NOT:**
- Generate user quotes (comes from Step 1)
- Invent competitor info (comes from Step 2)
- Guess engagement metrics (comes from data_signals)
- Self-assess confidence (computed from data anchor widths)

### Prompt Structure

```
[System Prompt]
  Role definition + analysis principles + language instruction

[User Prompt]
  1. Opportunity overview (cluster title + summary)
  2. Evidence from posts (Step 1 output — full structured bundle)
  3. Market research results (Step 2 output — full structured bundle)
  4. Objective data signals (computed data_signals)
  5. Scoring data anchors (per-dimension suggested ranges with justification)
  6. User profile + personalization directive
  7. Historical context (if recurring opportunity)
  8. Relevance-type-specific analysis directive
  9. Output format requirements (JSON schema)
```

### Relevance-Type Differentiated Directives

**core_match:**
```
This opportunity DIRECTLY matches the user's profile and interests.

Maximize actionability in your analysis:
- MVP scope: list 3-5 specific features, not vague descriptions
- Suggested approach: name specific technologies, libraries, APIs
- Action plan: reference the user's existing skills and resources (bird-in-hand)
- Differentiation: specific positioning against verified competitors
- Validation experiment: a testable hypothesis they can run this week
```

**adjacent:**
```
This opportunity is RELATED to the user's domain but not a direct match.

Focus on the bridge in your analysis:
- What skills from their background transfer directly?
- What's the learning curve for the unfamiliar parts?
- Is there a lower-risk entry point (plugin, integration, niche angle)?
- Action plan: focus on exploration and learning before building
- Be honest about the gap between current skills and what's needed
```

**discovery:**
```
This is NEW territory for the user — outside their usual domain.

Focus on the big picture in your analysis:
- Why is this opportunity interesting and timely?
- What's the market narrative?
- Keep feasibility assessment high-level (don't specify tech stack)
- Action plan: suggest research and observation, not building
- Frame as "worth watching" rather than "go build this"
```

### Output Schema (Final)

Output is structured in three information tiers for progressive disclosure.

**Theoretical basis**: Iyengar & Lepper's choice overload research — users make better decisions with layered information than flat dumps of 25+ fields.

```json
{
  // ── Tier 1: Scan (2-second decision: worth clicking?) ──

  "title": "Clear, specific product opportunity title",
  "one_liner": "One sentence: what this product does and for whom",
  "signal_hook": "Why this is a real signal — cite specific evidence",
  "category": "devtools | productivity | ai_app | saas | mobile_app | browser_extension | api_service | data_tool | automation | other",
  "overall_score": 0-100,
  "confidence_level": "high | medium | low",  // computed from data, not LLM

  // ── Tier 2: Quick Evaluate (1-minute decision: worth serious consideration?) ──

  "tldr": {
    "pain": "One sentence: what's the pain and how strong is the evidence?",
    "competition": "One sentence: what's the competitive landscape?",
    "feasibility": "One sentence: how hard to build?",
    "timing": "One sentence: why now?",
    "action": "One sentence: the most valuable first step"
  },
  "verdict": "strongly_recommended | worth_considering | watch | not_recommended — followed by 2-3 sentences",

  // ── Tier 3: Deep Evaluation (5+ minutes: should I act?) ──

  // Pain analysis (synthesized from Step 1 evidence)
  "pain_description": "3-5 sentences synthesizing Step 1 pain_points",
  "user_voices": [],           // INJECTED from Step 1 user_quotes, not LLM-generated
  "pain_frequency": "daily | weekly | monthly | occasional",
  "pain_severity": "blocking | painful | annoying | mild",

  // Market (from Step 2 + data_signals)
  "target_user": "Specific user persona",
  "market_assessment": "Qualitative market assessment (replaces market_size_hint)",
  "willingness_to_pay": "Based on Step 1 pay_signals + Step 2 pricing_landscape",

  // Competition (verified data from Step 2)
  "competitors": [],           // INJECTED from Step 2, not LLM-generated
  "competitive_landscape": "blue_ocean | has_gaps | red_ocean",
  "differentiation_angle": "Specific differentiation direction (replaces moat_possibility)",

  // Feasibility (primary LLM judgment area)
  "technical_complexity": "low | medium | high — with justification",
  "suggested_approach": "Technical direction recommendation",
  "mvp_scope": "Minimum feature set to validate",
  "estimated_effort": "days | one_two_weeks | month | months",

  // Risks & Barriers (split per Isurus framework)
  "risks": "Top 2 uncertain risks that need validation",
  "barriers": "Top 2 known adoption friction points to solve in product",

  // Action Plan (Effectuation framework)
  "action_plan": {
    "bird_in_hand": "What the user already has that applies (references profile facts)",
    "affordable_loss": "Minimum validation cost: X days / Y yuan, worst case outcome",
    "validation_experiment": "Concrete validation method (post on r/XXX, landing page, etc.)",
    "first_move": "One thing to do today"
  },
  "monetization_model": "subscription | freemium | usage_based | one_time | open_source_plus",

  // Scoring (7 dimensions + chain-of-thought)
  "scoring_reasoning": {
    "pain": "Reasoning referencing data anchors...",
    "market": "Reasoning...",
    "competition": "Reasoning...",
    "feasibility": "Reasoning...",
    "timing": "Reasoning...",
    "monetization": "Reasoning..."
  },
  "pain_score": 0-10,
  "market_score": 0-10,
  "competition_score": 0-10,
  "feasibility_score": 0-10,
  "timing_score": 0-10,
  "monetization_score": 0-10
  // preference_match_score: from prematch, not in Step 3 output
  // overall_score: computed in code, not by LLM
  // confidence_level: computed from data anchor widths, not by LLM
}
```

### Fields NOT Generated by Step 3 LLM

| Field | Source | Reason |
|-------|--------|--------|
| `user_voices` | Step 1 `user_quotes` | Verified by design, no hallucination |
| `competitors` | Step 2 `competitors` | Web-verified, real URLs and pricing |
| `preference_match_score` | Stage 2.7 prematch | Already computed |
| `overall_score` | Code computation | Weighted formula, not LLM judgment |
| `confidence_level` | Code computation | Derived from data anchor widths |
| `data_signals` | Code computation | Real engagement metrics |

---

## 7-Dimension Scoring Framework

### Theoretical Basis

Derived from cross-framework analysis of 6 entrepreneurship evaluation models:
Timmons Model, Duke Framework, POEM, YC/Paul Graham, 5D Vision, Isurus Six Dimensions.

See [research document](./2026-03-06-stage3-deep-analysis-research.md) for full analysis.

### Dimensions and Weights

| Dimension | Weight | What It Measures | Primary Data Source |
|-----------|--------|-----------------|-------------------|
| **Pain** | 25% | Severity x frequency | Step 1 pain_points + data_signals |
| **Market** | 15% | Audience size x growth | data_signals + Step 2 market_context |
| **Competition** | 10% | Landscape x differentiation gap | Step 2 verified competitors |
| **Feasibility** | 15% | Technical complexity x solo-dev viability | Step 2 open_source + LLM |
| **Timing** | 10% | Why now? Market readiness | data_signals recency/trend + Step 2 timing_signals |
| **Monetization** | 10% | Willingness to pay x pricing headroom | Step 1 pay_signals + Step 2 pricing |
| **Founder Fit** | 15% | Skill/interest alignment | Stage 2.7 prematch |

### Overall Score Formula

```python
overall_score = round(
    pain_score * 2.5 +          # 25%
    market_score * 1.5 +         # 15%
    competition_score * 1.0 +    # 10%
    feasibility_score * 1.5 +    # 15%
    timing_score * 1.0 +         # 10%
    monetization_score * 1.0 +   # 10%
    founder_fit_score * 1.5,     # 15%
    1
)
```

### Scoring Mechanism: Data Anchors + LLM Reasoning + Post-Validation

**Layer 1: Data Anchors** — Code computes suggested score ranges before calling LLM:

```python
# Pain anchor
blocking_count = sum(1 for p in pain_points if p["severity"] == "blocking")
painful_count = sum(1 for p in pain_points if p["severity"] == "painful")
engagement = data_signals["total_upvotes"] + data_signals["total_comments"]

if blocking_count >= 2 or (blocking_count >= 1 and engagement > 200):
    pain_range = (7, 9)
elif painful_count >= 2 or engagement > 100:
    pain_range = (5, 7)
elif engagement > 30:
    pain_range = (3, 5)
else:
    pain_range = (1, 4)

# Market anchor
platform_count = data_signals["platform_count"]
post_count = data_signals["post_count"]

if platform_count >= 4 and post_count >= 15:
    market_range = (7, 9)
elif platform_count >= 3 or post_count >= 10:
    market_range = (5, 7)
elif platform_count >= 2 or post_count >= 5:
    market_range = (3, 5)
else:
    market_range = (1, 4)

# Competition anchor
competitor_count = len(step2_competitors)
has_free = any("free" in c["pricing"].lower() or "open source" in c["pricing"].lower()
               for c in step2_competitors)

if competitor_count == 0:
    competition_range = (8, 10)
elif competitor_count <= 2 and not has_free:
    competition_range = (6, 8)
elif competitor_count <= 4:
    competition_range = (4, 6)
else:
    competition_range = (1, 4)

# Timing anchor
avg_age = data_signals.get("avg_post_age_days")
trend = trend_direction  # new/rising/stable/declining
has_recent_dev = step2_timing["recent_developments"] != "None found"

if avg_age and avg_age < 7 and trend in ("new", "rising") and has_recent_dev:
    timing_range = (7, 9)
elif avg_age and avg_age < 14 and trend != "declining":
    timing_range = (5, 7)
elif trend == "declining":
    timing_range = (1, 3)
else:
    timing_range = (3, 5)

# Monetization anchor
pay_signal_count = len(step1_pay_signals)
has_pricing_data = bool(step2_pricing_landscape)
has_paying_examples = bool(step2_monetization_evidence.get("paying_user_signals"))

if pay_signal_count >= 2 and has_paying_examples:
    monetization_range = (7, 9)
elif pay_signal_count >= 1 or has_pricing_data:
    monetization_range = (4, 6)
else:
    monetization_range = (2, 4)

# Feasibility: no data anchor (primary LLM judgment area)
# Founder Fit: from prematch, not scored by Step 3
```

**Layer 2: LLM Chain-of-Thought** — Prompt injects anchors with instruction:

```
## Scoring Data Anchors

Based on objective data, here are suggested score ranges.
Score within these ranges unless you have strong reasoning to deviate (max +/-1.5).

- Pain: [X-Y] — {evidence summary}
- Market: [X-Y] — {evidence summary}
- Competition: [X-Y] — {evidence summary}
- Timing: [X-Y] — {evidence summary}
- Monetization: [X-Y] — {evidence summary}
- Feasibility: no data anchor (use your technical judgment)

You MUST write scoring_reasoning for each dimension BEFORE assigning scores.
```

**Layer 3: Post-Validation** — Code clamps outliers:

```python
MAX_DEVIATION = 1.5

def validate_scores(scores: dict, anchors: dict) -> dict:
    for dim in ["pain", "market", "competition", "timing", "monetization"]:
        if dim not in anchors:
            continue
        low, high = anchors[dim]
        key = f"{dim}_score"
        score = scores.get(key, 5.0)
        clamped = max(low - MAX_DEVIATION, min(high + MAX_DEVIATION, score))
        if clamped != score:
            scores[key] = round(clamped, 1)
    return scores
```

### Confidence Level Computation

Computed from data anchor range widths, not LLM self-assessment.

```python
def compute_confidence(anchors: dict) -> str:
    widths = [high - low for low, high in anchors.values()]
    avg_width = sum(widths) / len(widths)
    if avg_width <= 2.0:
        return "high"
    elif avg_width <= 3.0:
        return "medium"
    else:
        return "low"
```

---

## Action Plan Design (Effectuation Framework)

**Theoretical basis**: Sarasvathy's Effectuation Theory — expert entrepreneurs decide based on affordable loss and available means, not expected returns.

The action_plan section uses effectuation's principles:

| Principle | Field | What It Answers |
|-----------|-------|----------------|
| Bird-in-Hand | `bird_in_hand` | What do you already have that applies? (references user profile facts) |
| Affordable Loss | `affordable_loss` | What's the minimum investment to test? What's the worst case? |
| — | `validation_experiment` | Concrete experiment: post on r/XXX, build landing page, etc. |
| — | `first_move` | One thing to do today |

For **core_match** opportunities, `bird_in_hand` explicitly references the user's profile facts (skills, projects, networks).

For **discovery** opportunities, `bird_in_hand` is less specific and `first_move` focuses on research rather than building.

---

## Risk & Barrier Separation

**Theoretical basis**: Isurus Six Dimensions framework separates "Barriers" from risk assessment.

| | Risks | Barriers |
|---|---|---|
| Nature | Uncertain | Known |
| Example | "Market might be too small" | "Users must migrate from X, takes 2 weeks" |
| User action | Validate | Design solution |

Both fields limited to top 2 items each for scannability.

---

## Field Changes Summary

### Opportunity Model

**New fields:**
- `timing_score` (Float) — new scoring dimension
- `monetization_score` (Float) — new scoring dimension
- `scoring_reasoning` (JSONB) — chain-of-thought per dimension
- `action_plan` (JSONB) — effectuation-based action plan
- `barriers` (Text) — known adoption friction points
- `differentiation_angle` (Text) — replaces moat_possibility
- `market_assessment` (Text) — replaces market_size_hint

**Removed fields (stop populating, keep column for backward compat):**
- `demand_evidence` — replaced by data_signals (already exists)
- `revenue_potential` — unreliable LLM hallucination
- `pricing_reference` — replaced by Step 2 pricing_landscape in market_assessment
- `moat_possibility` — replaced by differentiation_angle

**Renamed conceptually (may keep DB column name):**
- `key_risks` → now only contains uncertain risks (barriers separated out)
- `market_size_hint` → `market_assessment` (honest qualitative description)

**Changed source:**
- `user_voices` — now from Step 1 extraction, not Step 3 LLM generation
- `competitors` — now from Step 2 web verification, not Step 3 LLM fabrication

### Overall Score Recomputation

Old: `pain*3.0 + market*2.0 + feasibility*1.5 + competition*1.5 + preference*2.0`
New: `pain*2.5 + market*1.5 + competition*1.0 + feasibility*1.5 + timing*1.0 + monetization*1.0 + fit*1.5`

---

## Pipeline Integration

### Flow in `run_for_user()`

```
existing: prematch → deep_analyzer.analyze_all()
new:      prematch → evidence_extractor.extract_all()
                   → market_researcher.research_all()
                   → deep_synthesizer.synthesize_all()
```

### New Modules

| Module | File | Class |
|--------|------|-------|
| Step 1 | `analyzers/stage3_evidence.py` | `EvidenceExtractor` |
| Step 2 | `analyzers/stage3_research.py` | `MarketResearcher` |
| Step 3 | `analyzers/stage3_synthesis.py` | `DeepSynthesizer` |
| Scoring | `analyzers/stage3_scoring.py` | `ScoringAnchors` (data anchor computation + post-validation) |

Old `stage3_deep_analysis.py` kept for fallback but deprecated.

### SSE Progress Updates

```
analyzing: "Extracting evidence (5/25)"        → Step 1
analyzing: "Researching markets (3/25)"         → Step 2
analyzing: "Deep analysis (8/25)"               → Step 3
```

---

## Cost Estimate (per pipeline run, 25 clusters)

| Component | Calls | Model | Est. Cost |
|-----------|-------|-------|-----------|
| Step 1 extraction | 25 | fast | ~0.5 yuan |
| Step 2 web search | ~160 searches | web_search tool | ~0.64 yuan |
| Step 2 LLM | 25 | standard | ~2.0 yuan |
| Step 3 synthesis | 25 | standard | ~2.5 yuan |
| **Total Stage 3** | | | **~5.6 yuan** |
| Current Stage 3 | 25 | standard | ~2.5 yuan |
| **Delta** | | | **+3.1 yuan/run** |

Acceptable for the quality improvement. Daily cost increase ~3 yuan per user.

---

## Frontend Impact

### New fields to display:
- `timing_score`, `monetization_score` in score breakdown
- `scoring_reasoning` in expandable section
- `action_plan` as a highlighted section (effectuation)
- `barriers` separate from `risks`
- `confidence_level` badge on cards
- `differentiation_angle` replaces moat display

### Removed from display:
- `demand_evidence` (use data_signals instead)
- `revenue_potential`
- `pricing_reference`

### Information tier support:
- Tier 1 (card): title, score, one_liner, signal_hook, confidence
- Tier 2 (expanded): tldr (5 fields), verdict
- Tier 3 (detail page): everything else
