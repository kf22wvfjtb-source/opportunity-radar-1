# Pipeline Quality Improvements — Phase 1 Design

## Status: Approved (2026-03-04)

## Overview

Phase 1 of a 3-phase pipeline improvement roadmap. Focused on **credibility and foundational intelligence** — ensuring analysis results are trustworthy and enabling cross-day trend tracking.

### Three-Phase Roadmap

| Phase | Theme | Goal |
|-------|-------|------|
| **1 (this doc)** | Credibility + Foundation | "Users trust the analysis" |
| 2 | Differentiation | "The tool gets smarter over time" |
| 3 | Depth + Actionability | "From insight to action" |

---

## Phase 1 Changes

### 1-A. User Voices Citation Verification

**Problem:** Stage 3's `user_voices` field may contain LLM-fabricated quotes that don't appear in the source posts. This undermines user trust.

**Solution:**

1. **Prompt constraint** — Add to Stage 3 deep analysis prompt:
   > "Each user_voice MUST be a direct quote from the provided posts or comments. Include the post index number as source. Do NOT paraphrase or fabricate quotes."

2. **Backend verification** — After Stage 3 returns results, validate each `user_voice`:
   - Check if the quote text is a substring of any post `content` or `top_comments` in the cluster
   - Allow fuzzy matching (≥80% character overlap) for minor formatting differences
   - Mark each voice as `verified: true/false`

3. **User Voice format upgrade:**
   ```json
   {
     "quote": "I've been looking for this for months...",
     "source_index": 2,
     "source_url": "https://reddit.com/...",
     "verified": true
   }
   ```

4. **Frontend treatment:**
   - Verified quotes: show with checkmark icon and clickable source link
   - Unverified quotes: either remove entirely or show with a "may be paraphrased" indicator

**Files affected:**
- `backend/src/app/analyzers/stage3_deep_analysis.py` — prompt modification
- `backend/src/app/services/pipeline.py` — add verification logic in `run_for_user()`
- `backend/src/app/models/opportunity.py` — update `user_voices` field schema
- Frontend opportunity detail component — update rendering

---

### 1-B. Data-Driven Market Signals

**Problem:** Market analysis (demand, willingness-to-pay, market size) is entirely LLM speculation. Real engagement data (upvotes, comments, post count) exists in the pipeline but is not surfaced to users.

**Solution:**

Compute a `data_signals` object from the cluster's raw post data during `run_for_user()` post-processing, and store alongside LLM analysis.

```json
{
  "post_count": 12,
  "total_upvotes": 847,
  "total_comments": 143,
  "platform_count": 3,
  "platforms": {"reddit": 7, "hn": 3, "v2ex": 2},
  "avg_post_age_days": 5.2,
  "has_willingness_to_pay": true,
  "pay_signal_count": 3,
  "max_single_post_score": 342
}
```

**Field definitions:**
- `post_count`: Number of posts in the cluster
- `total_upvotes`: Sum of all `score` values from constituent posts
- `total_comments`: Sum of all `num_comments` values
- `platform_count`: Number of distinct platforms
- `platforms`: Breakdown by platform
- `avg_post_age_days`: Average days since posts were published (freshness indicator)
- `has_willingness_to_pay`: True if any post's `pain_type` is `"willingness_to_pay"`
- `pay_signal_count`: Count of posts with `pain_type == "willingness_to_pay"`
- `max_single_post_score`: Highest individual post score (virality indicator)

**Frontend display:** Show as a "Data Signals" card in the opportunity detail panel, visually separated from LLM analysis. Example:

```
📊 Data Signals
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
12 posts  ·  3 platforms  ·  847 upvotes  ·  143 comments
3 posts express willingness to pay
Most viral post: 342 upvotes
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

**Files affected:**
- `backend/src/app/services/pipeline.py` — add `_compute_data_signals()` method
- `backend/src/app/models/opportunity.py` — add `data_signals` JSONB column
- Alembic migration for new column
- Frontend opportunity detail component — add data signals card

---

### 1-C. Historical Opportunity Matching (Stage 2.5)

**Problem:** Every pipeline run creates brand-new opportunities. The `occurrence_count` and `trend_direction` fields exist on the Opportunity model but are always set to `1` / `"new"`. No cross-day intelligence exists.

**Solution: Full LLM Batch Matching**

After Stage 2 clustering and before Stage 3 deep analysis, add a matching step that compares today's clusters against historical opportunities using the `fast` LLM model.

**Why LLM over Embedding/Keywords:**
- Cost is negligible (~$0.001/day even with Claude Haiku)
- Higher accuracy for semantic matching ("Node.js auth" ↔ "JS backend authentication")
- Simpler implementation — no embedding infrastructure needed
- Scales fine for current data volume (~200 historical opportunities)

**Algorithm:**

```
1. Query past 30 days of opportunities for the same user (title + one_liner only)
2. Send ONE prompt to fast LLM:
   - Today's 25 cluster titles
   - 200 historical opportunity titles
   - Ask: "For each cluster, find the historical opportunity it matches (same underlying problem/need). Return null if no match."
3. Parse response: {cluster_index: matched_opportunity_id | null}
4. For matched clusters:
   - Update historical opportunity: occurrence_count += 1, last_seen_at = now
   - Inject history context into Stage 3 prompt: "This opportunity has been seen {N} times over {D} days"
5. Compute trend_direction:
   - occurrence_count grew over last 3 consecutive days → "rising"
   - appeared but didn't grow → "stable"
   - last seen > 7 days ago → "declining"
   - first time → "new"
```

**Prompt design:**

```
You are matching today's opportunity clusters with historical opportunities.
Two items match if they describe the SAME underlying user pain point or product opportunity,
even if worded differently.

Today's clusters:
1. [cluster_title_1]
2. [cluster_title_2]
...

Historical opportunities (past 30 days):
A. [opp_id_1] "title_1" (seen 3 times, last 2 days ago)
B. [opp_id_2] "title_2" (seen 1 time, last 5 days ago)
...

Return JSON: {"matches": {"1": "A", "2": null, "3": "B", ...}}
Only match if you are confident they describe the same problem. When in doubt, return null.
```

**Data flow:**

```
Stage 2 output (clusters)
  → Query opportunity_repo.get_recent(user_id, days=30)
  → LLM batch matching (1 fast call)
  → For matched: update existing opportunity record
  → For unmatched: mark as "new"
  → Enrich cluster metadata with history context
  → Pass to Stage 3
```

**Edge cases:**
- If historical opportunities > 500, truncate to most recent 200 (by last_seen_at)
- If 0 historical opportunities (first run), skip matching entirely
- If LLM returns malformed JSON, treat all as unmatched (safe fallback)

**Files affected:**
- `backend/src/app/services/pipeline.py` — add `_match_historical_opportunities()` method, call between Stage 2 and 3
- `backend/src/app/repos/opportunity_repo.py` — add `get_recent_titles(user_id, days)` method
- `backend/src/app/analyzers/stage3_deep_analysis.py` — accept and use `history_context` in prompt
- `backend/src/app/models/opportunity.py` — `occurrence_count` and `trend_direction` start being properly updated

---

## Combined Data Model Changes

### Opportunity model additions:

| Field | Type | Default | Purpose |
|-------|------|---------|---------|
| `data_signals` | JSONB | `{}` | Real engagement data from source posts |

### Opportunity model changes:

| Field | Current behavior | New behavior |
|-------|-----------------|--------------|
| `occurrence_count` | Always `1` | Incremented on historical match |
| `trend_direction` | Always `"new"` | Computed: `new`/`rising`/`stable`/`declining` |
| `last_seen_at` | Set to creation time | Updated on each re-occurrence |
| `user_voices` | Free-text array | Structured objects with `source_index`, `source_url`, `verified` |

---

## Implementation Notes

- All three changes are **independent** and can be implemented in parallel
- 1-A and 1-B are low-risk, low-complexity changes
- 1-C (historical matching) is medium complexity; the LLM matching prompt will need iteration to get match quality right
- None of these changes alter the existing pipeline stages — they add new processing between/after stages
- Database migration needed for `data_signals` column and `user_voices` schema change

## Dependencies

- Phase 2 (trend tracking, adaptive scoring) builds on 1-C's historical matching foundation
- Phase 2 (Radar Tracker data) requires 1-C's `trend_direction` and `occurrence_count` to be real
