# Pipeline Quality Improvements — Phase 3 Design

## Status: Approved (2026-03-04)

## Overview

Phase 3 of a 3-phase pipeline improvement roadmap. Focused on **depth and actionability** — improving analysis credibility through verification and helping users take concrete action on opportunities.

**Prerequisites:** Phase 1 and Phase 2 should be implemented first.

**Theme:** "From insight to action"

---

## Phase 3 Changes

### 3-A. Competitor Verification (Top 10 Only)

**Problem:** Stage 3's competitor lists are entirely LLM-generated. Competitors may not exist, may have shut down, or may have incorrect URLs/pricing. This undermines the credibility of the analysis.

**Solution: Lightweight HTTP + Search Verification**

Apply verification only to high-scoring opportunities to control costs.

```python
async def verify_competitors(opportunities: list[dict]) -> list[dict]:
    """Verify competitors for top-scoring opportunities."""
    top_opps = [o for o in opportunities if o["overall_score"] >= 70]

    for opp in top_opps:
        for comp in opp.get("competitors", [])[:3]:  # Max 3 per opportunity
            comp["verified"] = False

            # Step 1: URL reachability check
            if comp.get("url"):
                try:
                    status = await http_head(comp["url"], timeout=5)
                    comp["url_reachable"] = (200 <= status < 400)
                    comp["verified"] = comp["url_reachable"]
                except:
                    comp["url_reachable"] = False

            # Step 2 (optional): Search API confirmation
            # Only if search API is configured
            if search_api_available and not comp["verified"]:
                results = await search_api(f"{comp['name']} software tool site")
                comp["search_found"] = any(
                    is_product_page(r) for r in results[:5]
                )
                comp["verified"] = comp["search_found"]

    return opportunities
```

**Cost analysis:**
- URL checks: ~30 HTTP HEAD requests (10 opps × 3 competitors), pure network cost
- Search API (optional): ~30 queries, ~$0.01 with Bing Search API
- Total: essentially free without search API, ~$0.01/day with it

**Scope control:**
- Only `overall_score >= 70` opportunities (typically 3-10)
- Max 3 competitors verified per opportunity
- 5-second timeout per HTTP request
- Graceful degradation: if verification fails, competitor is shown without checkmark (not removed)

**Frontend display:**
```
Competitor Analysis
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✓ Competitor A  — $29/mo — "Users complain about slow UI"
✓ Competitor B  — Free    — "Missing API support"
⚠ Competitor C  — Could not verify (URL unreachable)
```

**Files affected:**
- `backend/src/app/services/pipeline.py` — add `_verify_competitors()` post-processing step
- Frontend opportunity detail — show verification status on competitors
- No model changes needed (verification status stored in existing JSONB `competitors` field)

---

### 3-B. Personalized Validation Plan

**Problem:** Current `mvp_scope` and `suggested_approach` fields are generic ("Build a Chrome extension that..."). Users need specific, actionable next steps tailored to their skills and situation.

**Solution: Enhanced Stage 3 Prompt with Validation Plan Output**

Add a `validation_plan` field to the Stage 3 deep analysis prompt output:

```
## Additional Required Output Field: validation_plan

Based on the user's profile (tech stack, interests, target market),
generate a concrete, time-boxed validation plan.

"validation_plan": {
  "timeframe": "weekend" | "one_week" | "two_weeks",
  "key_assumption": "The single most critical assumption to validate first",
  "quick_win": "The one thing you can do in 1 hour to test viability",
  "steps": [
    {
      "action": "Post a 'Show HN' describing your approach",
      "effort": "2 hours",
      "purpose": "Validate demand before building",
      "tools": ["Hacker News"]
    },
    {
      "action": "Build landing page with FastAPI + React",
      "effort": "4 hours",
      "purpose": "Measure organic interest via email signups",
      "tools": ["FastAPI", "React", "Vercel"]
    },
    {
      "action": "Contact 3 users from original threads for 15-min interviews",
      "effort": "3 hours",
      "purpose": "Understand specific workflow pain points",
      "tools": ["Reddit DM", "Email"]
    }
  ]
}
```

**Personalization key:** The user's UserFacts (tech stack, target market, interests) are already injected into the Stage 3 prompt via the preference profile. The validation plan instructions leverage this:

> "Generate validation steps using the user's known tech stack and targeting their preferred audience. Reference specific tools and platforms the user is familiar with."

**Example personalized vs generic output:**

| Aspect | Generic (current) | Personalized (new) |
|--------|-------------------|-------------------|
| Build suggestion | "Build an MVP" | "Build with FastAPI + React (your stack)" |
| Validation | "Test with users" | "Post in r/SideProject, contact 3 users from the original Reddit thread" |
| Timeframe | None | "Weekend project — 8 hours total" |
| First step | None | "Spend 1 hour writing a problem description and posting to Indie Hackers" |

**Files affected:**
- `backend/src/app/analyzers/stage3_deep_analysis.py` — extend prompt with `validation_plan` output field
- `backend/src/app/models/opportunity.py` — add `validation_plan` JSONB column (or store in existing JSONB)
- Frontend opportunity detail — add validation plan section
- Alembic migration

---

### 3-C. Competitor Gap Analysis

**Problem:** Current competitor analysis lists competitors with basic info (name, URL, pricing, generic complaints). It doesn't help users understand WHERE to compete — what specific gaps exist that they could exploit.

**Solution: Enhanced Competitor Prompt with Gap-Focused Analysis**

Modify the Stage 3 prompt's competitor section to require evidence-based gap analysis:

```
For each competitor, analyze:
1. "user_complaints": Direct quotes from the source posts where users express frustration
   with this competitor (MUST be from actual posts, with source_index reference)
2. "pricing_pain": Specific pricing complaints from posts (e.g., "too expensive for solo devs")
3. "feature_gaps": Features users explicitly asked for that the competitor doesn't have
4. "your_entry_point": Based on the complaints and gaps, suggest a specific differentiation strategy

The competitor analysis MUST be grounded in the actual post content.
Do NOT speculate about competitor weaknesses — only cite what users have actually said.
```

**Enhanced competitor format:**

```json
{
  "name": "Competitor A",
  "url": "https://...",
  "pricing": "$29/mo",
  "user_complaints": [
    {
      "complaint": "UI is too slow for large datasets",
      "source_post_index": 3,
      "verified": true
    }
  ],
  "pricing_pain": "Users feel $29/mo is too expensive for solo developers",
  "feature_gaps": ["No API access", "No bulk export", "No team collaboration"],
  "your_entry_point": "Offer a free tier with API access, targeting solo devs who need automation"
}
```

**Important constraint:** `user_complaints` follows the same verification approach as 1-A (User Voices) — quotes must come from actual posts and are verified against source content.

**Files affected:**
- `backend/src/app/analyzers/stage3_deep_analysis.py` — modify competitor section of prompt
- Frontend opportunity detail — enhanced competitor display with gap analysis

---

## Combined Data Model Changes

### Existing table changes: `opportunities`

| New Field | Type | Purpose |
|-----------|------|---------|
| `validation_plan` | JSONB | Personalized action steps |

Note: Competitor verification status and gap analysis are stored within the existing `competitors` JSONB field — no new columns needed.

---

## Implementation Order

1. **3-C first** (competitor gap analysis) — pure prompt change, no infra needed
2. **3-B second** (validation plan) — prompt change + new model field + frontend
3. **3-A last** (competitor verification) — requires HTTP client setup, optional search API

## Cost Impact

| Change | Additional LLM cost | Other cost |
|--------|--------------------|-----------|
| 3-A Competitor verification | $0 | ~$0.01/day (search API, optional) |
| 3-B Validation plan | ~$0 (added to existing Stage 3 prompt) | None |
| 3-C Competitor gap analysis | ~$0 (modified existing Stage 3 prompt) | None |

All Phase 3 changes are essentially zero additional cost — they modify existing prompts rather than adding new LLM calls.

---

## Full Roadmap Summary

| Phase | Changes | Theme | Key Metric |
|-------|---------|-------|------------|
| **1** | 1-A Citation verification, 1-B Data signals, 1-C Historical matching | Credibility | User trust in analysis accuracy |
| **2** | 2-A Adaptive weights, 2-B Category modifiers, 2-C Trend tracking | Differentiation | Personalization depth + trend detection |
| **3** | 3-A Competitor verification, 3-B Validation plan, 3-C Gap analysis | Actionability | User conversion from "read" to "act" |
