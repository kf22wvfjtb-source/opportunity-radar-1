# Stage 3 Profile Matching Optimization Design

## Status: Approved (2026-03-06)

## Problem

Stage 3 (deep analysis) handles user profile matching as a side-effect of the main analysis prompt. This leads to:

1. Quick Score ignores user preferences, wasting deep analysis quota on irrelevant clusters
2. Preference matching is purely LLM-subjective (single prompt, no structure)
3. Preference weight too low (15%) for meaningful personalization
4. Flat fact list without category grouping reduces LLM matching accuracy
5. No negative preferences
6. No behavioral feedback loop (star/dismiss don't improve future results)
7. matched_fact_ids unreliable (LLM guesses short IDs)

## Design Philosophy

**Personalize the analysis, not the selection.** Never filter out opportunities based on user profile. An opportunity radar should expand horizons, not narrow them.

- All clusters get analyzed regardless of profile match
- Different users see different analysis angles for the same opportunity
- Low match = "discovery" opportunity, not a rejected one
- Feedback loop influences ranking, never filtering
- Score caps prevent runaway self-reinforcement

## Solution: Pre-matching Step (Stage 2.7)

### Architecture Change

```
Stage 2 clusters (N)
  -> Stage 2.5: Historical matching (existing)
  -> Stage 2.7: Profile pre-matching (NEW, fast model)
       Input: cluster titles/summaries + structured user facts
       Output: per-cluster {relevance_type, match_score, matched_facts, connection, analysis_angle}
  -> Stage 3: Deep analysis (MODIFIED)
       Receives personalization_directive per cluster
       No longer guesses match score or fact IDs
```

### Stage 2.7 Pre-matching

One fast LLM call. Input: all cluster titles/summaries + user facts grouped by category. Output per cluster:

```json
{
  "relevance_type": "core_match | adjacent | discovery",
  "match_score": 0.0-10.0,
  "matched_fact_ids": ["a1b2c3d4"],
  "connection": "How this opportunity relates to the user's profile",
  "analysis_angle": "What perspective Stage 3 should analyze from"
}
```

**Relevance types:**
- `core_match`: directly hits user's skills/interests. Score range 6.0-8.5
- `adjacent`: related domain, bridgeable from user's profile. Score range 3.5-6.0
- `discovery`: new territory, no direct connection. Score range 2.0-4.0

**Score caps** to prevent filter bubble via ranking:
- Maximum: 8.5 (never 10, always leave room for discovery)
- Minimum: 2.0 (never 0, discovery opportunities stay visible)

### Stage 3 Modification

Replace the current "guess the match" behavior. Stage 3 receives a `personalization_directive` per cluster:

```
You are analyzing this opportunity for a developer with the following profile:
- Relevance: {relevance_type}
- Connection: {connection}
- Analysis angle: {analysis_angle}

Analyze from this perspective. The preference_match_score is {match_score} (pre-computed, do not override).
```

Stage 3 no longer outputs `preference_match_score` or `matched_fact_ids` — these come from Stage 2.7.

### Fact List Formatting

Current: flat list of strings.
New: grouped by category with negative preferences separated.

```
## Skills & Tech Stack
[a1b2c3d4] Proficient in Python and FastAPI (3 evidence, recent)
[b2c3d4e5] Experience with React frontend (2 evidence, 14d ago)

## Interests & Goals
[c3d4e5f6] Interested in AI-powered developer tools (2 evidence, recent)
[d4e5f6g7] Wants to build SaaS with recurring revenue (1 evidence, 30d ago)

## Not Interested (lower ranking, not filtering)
[e5f6g7h8] Not interested in blockchain/web3 (1 evidence, recent)
```

### Overall Score Weight Adjustment

```
Before: Pain(30%) + Market(20%) + Feasibility(20%) + Competition(15%) + Preference(15%)
After:  Pain(30%) + Market(20%) + Feasibility(15%) + Competition(15%) + Preference(20%)
```

## Behavioral Feedback System

### New Table: user_interactions

```sql
CREATE TABLE user_interactions (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id),
    opportunity_id UUID NOT NULL REFERENCES opportunities(id),
    action VARCHAR(30) NOT NULL,  -- 'view', 'dwell', 'click_source', 'star', 'dismiss'
    metadata JSONB,               -- {duration_ms, dismiss_reason, source_url}
    created_at TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX idx_interactions_user ON user_interactions(user_id, created_at DESC);
```

### Implicit Feedback (auto-collected, zero friction)

| Action | Signal | Weight |
|--------|--------|--------|
| Click to view detail | Mild positive | 0.3 |
| Dwell >30s on detail | Strong positive | 0.7 |
| Click source post link | Strong positive | 0.7 |

### Explicit Feedback (single click)

| Action | Signal | Weight |
|--------|--------|--------|
| Star (existing) | Strong positive | 1.0 |
| Dismiss | Strong negative | -1.0 |

### Dismiss Reasons (optional quick-select)

| Reason | Effect on facts |
|--------|----------------|
| "Not interested in this area" | Create negative preference fact |
| "Too generic / already knew" | Content quality signal, no fact update |
| "Not in my tech stack" | No fact update (tech stack can be learned) |

### Feedback -> Facts Pipeline

Before each pipeline run, aggregate recent interactions:
1. Query `user_interactions` since last pipeline run
2. For opportunities with strong positive signals: reinforce related category facts
3. For dismissed-with-reason: create negative preference fact if "not interested"
4. Feed updated facts into Stage 2.7

**Anti-reinforcement safeguard:** A single category's facts can contribute at most +2.0 to match_score from behavioral signals. This prevents "star AI -> see more AI -> star more AI" runaway loops.

## Edge Cases

### Empty or Insufficient Profile

| Facts count | Behavior |
|-------------|----------|
| 0 facts | Skip pre-matching. All clusters = `discovery`, score = 5.0. Stage 3 = generic analysis |
| 1-3 facts | Skip pre-matching. Stage 3 gets facts appended but no personalization directive |
| 4+ facts | Normal pre-matching execution |

### Stale Facts

Before pre-matching, compute average confidence of top facts. If average confidence < 1.0 (all facts old/contradicted), treat as "insufficient" and skip pre-matching.

### Too Many Clusters

If clusters > 20, chunk pre-matching into batches of 20 per LLM call (same pattern as Stage 1 chunked processing).

### Pre-matching LLM Failure

Graceful degradation: fall back to current behavior. All clusters get generic analysis, preference_match_score = 5.0 (neutral). Pipeline continues without interruption.

## Files Affected

### Backend (new)
- `backend/src/app/analyzers/stage2_7_prematch.py` — pre-matching logic
- `backend/src/app/models/user_interaction.py` — interaction tracking model
- `backend/src/app/repos/interaction_repo.py` — interaction CRUD
- Alembic migration for `user_interactions` table

### Backend (modified)
- `backend/src/app/analyzers/stage3_deep_analysis.py` — accept personalization_directive, remove self-scored preference matching
- `backend/src/app/services/pipeline.py` — wire Stage 2.7, update scoring weights, add feedback aggregation
- `backend/src/app/services/fact_consolidator.py` — handle negative preference facts in consolidation

### Frontend (modified)
- Opportunity card/list — add dismiss button + reason quick-select
- Opportunity detail — track view/dwell/click_source events
- API calls — new interaction tracking endpoint

### Frontend (new)
- `POST /api/v1/interactions` — record user interactions
- `GET /api/v1/interactions/summary` — (optional) show user their interaction patterns

## Dependencies

- Builds on Phase 1's existing historical matching (Stage 2.5) and data_signals
- Phase 2 adaptive scoring (from pipeline quality roadmap) can later use the interaction data from this design
