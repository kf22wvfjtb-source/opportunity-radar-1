# Pipeline Quality Improvements — Phase 2 Design

## Status: Approved (2026-03-04)

## Overview

Phase 2 of a 3-phase pipeline improvement roadmap. Focused on **differentiation** — making the system learn from user behavior and surface meaningful trends.

**Prerequisite:** Phase 1 (especially 1-C Historical Matching) must be implemented first.

**Theme:** "The tool gets smarter over time"

---

## Phase 2 Changes

### 2-A. Adaptive Scoring Weights

**Problem:** All users share the same hardcoded scoring formula:
```python
overall = pain×3.0 + market×2.0 + feasibility×2.0 + competition×1.5 + preference×1.5
#         30%        20%           20%               15%               15%
```
This ignores that different users prioritize different dimensions. A technical founder may care more about feasibility; a business-oriented founder may prioritize market size.

**Solution: Difference Vector Method**

When a user accumulates ≥15 feedback actions (interested + dismissed), compute personalized weights:

```python
def compute_personalized_weights(user_id: str) -> dict[str, float]:
    interested = get_opportunities(user_id, feedback="interested")
    dismissed = get_opportunities(user_id, feedback="dismissed")

    # Extract sub-scores: [pain, market, feasibility, competition, preference]
    avg_interested = mean([o.sub_scores for o in interested], axis=0)
    avg_dismissed = mean([o.sub_scores for o in dismissed], axis=0)

    # Difference vector: dimensions that differ most influence user's choices most
    diff = abs(avg_interested - avg_dismissed)

    # Normalize to weights, with minimum 5% floor per dimension
    raw_weights = {dim: max(d, 0.05) for dim, d in zip(DIMENSIONS, diff)}
    total = sum(raw_weights.values())
    weights = {dim: w / total for dim, w in raw_weights.items()}

    return weights
    # Example output: {"pain": 0.04, "market": 0.03, "feasibility": 0.45,
    #                  "competition": 0.05, "preference": 0.44}
```

**Trigger conditions:**
- First calculation: ≥15 feedback actions accumulated
- Recalculation: every 5 new feedback actions
- Manual trigger: "Recalibrate" button in Settings > Personalization

**Safety guardrails:**
- Minimum 5% weight per dimension (no dimension can be fully ignored)
- If difference vector is near-zero (no clear pattern), keep default weights
- Show user their personalized weights with explanation

**Storage:** `UserPreferenceProfile.personalized_weights` (JSONB):
```json
{
  "pain": 0.04, "market": 0.03, "feasibility": 0.45,
  "competition": 0.05, "preference": 0.44,
  "computed_at": "2026-03-04T10:00:00Z",
  "sample_size": 18
}
```

**Pipeline integration:** In `pipeline.py`, `_compute_overall_score()` checks for personalized weights before using defaults:
```python
weights = user_profile.personalized_weights or DEFAULT_WEIGHTS
```

**Files affected:**
- `backend/src/app/services/pipeline.py` — use personalized weights in `_compute_overall_score()`
- `backend/src/app/services/weight_optimizer.py` — new file, weight computation logic
- `backend/src/app/models/preference.py` — add `personalized_weights` JSONB field
- `backend/src/app/api/v1/preferences.py` — add recalibrate endpoint
- Alembic migration
- Frontend Settings > Personalization — show weights + recalibrate button

---

### 2-B. Category Preference Auto-Adjustment

**Problem:** Users who consistently dismiss opportunities in certain categories (e.g., browser extensions) still see those categories ranked equally in future runs.

**Solution: Rule-Based Category Modifiers (no LLM needed)**

```python
def compute_category_modifiers(user_id: str, days: int = 30) -> dict[str, float]:
    """Compute per-category score multipliers from recent feedback."""
    stats = get_category_feedback_stats(user_id, days)
    # stats = {"devtools": {"interested": 5, "dismissed": 1},
    #          "browser_extension": {"interested": 0, "dismissed": 4}, ...}

    modifiers = {}
    for category, s in stats.items():
        total = s["interested"] + s["dismissed"]
        if total < 3:
            modifiers[category] = 1.0  # Not enough data
        else:
            ratio = s["interested"] / total
            if ratio >= 0.7:
                modifiers[category] = 1.15   # Strong preference: +15%
            elif ratio <= 0.3:
                modifiers[category] = 0.75   # Strong dislike: -25%
            else:
                modifiers[category] = 1.0    # Neutral

    return modifiers
```

**Application point:** In Stage 3's quick-scoring phase:
```python
adjusted_quick_score = quick_score * category_modifiers.get(cluster_category, 1.0)
```

This affects which clusters enter the Top 25 for deep analysis, effectively filtering out categories the user has repeatedly rejected.

**User transparency:** Display in Settings > Personalization:
```
Category Preferences (auto-computed from your feedback, last 30 days)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  devtools          ↑ +15%   (5 interested / 1 dismissed)
  browser_extension ↓ -25%   (0 interested / 4 dismissed)
  ai_app            — 0%     (3 interested / 2 dismissed)
  ...
  [Reset to Default]
```

**Storage:** `UserPreferenceProfile.category_modifiers` (JSONB)

**Files affected:**
- `backend/src/app/services/pipeline.py` — apply modifiers in Stage 3 quick-scoring
- `backend/src/app/services/weight_optimizer.py` — add category modifier computation
- `backend/src/app/models/preference.py` — add `category_modifiers` JSONB field
- Frontend Settings > Personalization — display category preferences
- Alembic migration

---

### 2-C. Full Trend Tracking (Extends Phase 1-C)

**Problem:** Phase 1-C establishes basic historical matching (occurrence_count, trend_direction). Phase 2 needs richer trend metrics to power the Radar Tracker module in the Daily Briefing redesign.

**Solution: OpportunityOccurrence Model + Trend Metrics Computation**

#### New Model: OpportunityOccurrence

```python
class OpportunityOccurrence(Base):
    __tablename__ = "opportunity_occurrences"

    id: Mapped[UUID]
    opportunity_id: Mapped[UUID]           # FK to first-seen Opportunity
    seen_date: Mapped[date]                # Date this occurrence was detected
    post_count: Mapped[int]                # How many posts matched that day
    total_upvotes: Mapped[int]             # Sum of post scores that day
    platforms: Mapped[dict] = mapped_column(JSONB)  # {"reddit": 3, "hn": 1}
    dominant_pain_type: Mapped[str]        # Most common pain_type that day

    __table_args__ = (
        UniqueConstraint("opportunity_id", "seen_date"),
    )
```

On each historical match (Phase 1-C), insert an occurrence record with that day's cluster data.

#### Trend Metrics Computation

```python
def compute_trend_metrics(occurrences: list[OpportunityOccurrence]) -> dict:
    if len(occurrences) < 2:
        return {"trend_status": "new", "days_active": 1}

    dates = sorted([o.seen_date for o in occurrences])
    post_counts = [o.post_count for o in occurrences]
    all_platforms = set()
    for o in occurrences:
        all_platforms.update(o.platforms.keys())

    # Growth rate: linear regression slope on post counts
    growth_rate = _linear_slope(post_counts) if len(post_counts) >= 3 else 0

    # Platform spread: how many platforms have seen this over time
    early_platforms = set(occurrences[0].platforms.keys())
    recent_platforms = set(occurrences[-1].platforms.keys())
    new_platforms = recent_platforms - early_platforms

    # Pain type evolution: has the pain type shifted?
    pain_types = [o.dominant_pain_type for o in occurrences]
    pain_evolution = None
    if pain_types[0] != pain_types[-1]:
        pain_evolution = f"{pain_types[0]} → {pain_types[-1]}"

    return {
        "first_seen": str(dates[0]),
        "last_seen": str(dates[-1]),
        "days_active": (dates[-1] - dates[0]).days + 1,
        "occurrence_count": len(occurrences),
        "post_count_history": post_counts,
        "growth_rate": round(growth_rate, 3),
        "total_platforms_ever": len(all_platforms),
        "new_platforms_recently": list(new_platforms),
        "pain_type_evolution": pain_evolution,
        "is_accelerating": _is_accelerating(post_counts),
    }
```

Store as `Opportunity.trend_metrics` (JSONB).

#### Radar Tracker Data Supply

The trend metrics directly power the 4 insight types designed in the Daily Briefing redesign:

| Radar Tracker Insight | Trigger Rule | Data Source |
|----------------------|-------------|-------------|
| **Rising pain point** | `growth_rate > 0.2 AND days_active >= 3` | `trend_metrics` |
| **Cross-platform signal** | `total_platforms_ever >= 3 AND new_platforms_recently not empty` | `trend_metrics` |
| **Interested opp update** | `feedback == "interested" AND new occurrence today` | `OpportunityOccurrence` + feedback |
| **Focus area surge** | `user's focus category post_count ↑ 30% week-over-week` | category aggregation |

#### API Endpoint for Radar Tracker

```
GET /api/v1/radar-tracker?date=2026-03-04
→ {
    "insights": [
      {
        "type": "rising_pain_point",
        "opportunity_id": "...",
        "title": "Node.js auth library frustration",
        "detail": "Seen 8 times over 12 days, growth rate 35%",
        "metric": {"days_active": 12, "growth_rate": 0.35}
      },
      ...
    ]
  }
```

**Files affected:**
- `backend/src/app/models/opportunity_occurrence.py` — new model
- `backend/src/app/repos/opportunity_occurrence_repo.py` — new repo
- `backend/src/app/services/pipeline.py` — create occurrences on historical match, compute trend_metrics
- `backend/src/app/models/opportunity.py` — add `trend_metrics` JSONB field
- `backend/src/app/api/v1/radar.py` — new endpoint for Radar Tracker data
- Alembic migration for new table + new column
- Frontend Radar Tracker component (part of Daily Briefing redesign)

---

## Combined Data Model Changes

### New table: `opportunity_occurrences`

| Column | Type | Purpose |
|--------|------|---------|
| `id` | UUID PK | Primary key |
| `opportunity_id` | UUID FK | References opportunities.id |
| `seen_date` | DATE | Date of occurrence |
| `post_count` | INT | Posts in cluster that day |
| `total_upvotes` | INT | Sum of post scores |
| `platforms` | JSONB | Platform breakdown |
| `dominant_pain_type` | VARCHAR | Most common pain type |

### Existing table changes: `user_preference_profiles`

| New Field | Type | Purpose |
|-----------|------|---------|
| `personalized_weights` | JSONB | Per-user scoring dimension weights |
| `category_modifiers` | JSONB | Per-category score multipliers |

### Existing table changes: `opportunities`

| New Field | Type | Purpose |
|-----------|------|---------|
| `trend_metrics` | JSONB | Rich trend data (growth_rate, platform evolution, etc.) |

---

## Implementation Order

1. **2-C first** (trend tracking) — builds directly on Phase 1-C, needed before Radar Tracker frontend
2. **2-B second** (category modifiers) — simple, independent, quick win
3. **2-A last** (adaptive weights) — requires accumulated feedback data to be useful

## Dependencies

- All of Phase 2 requires Phase 1-C (historical matching) to be implemented first
- 2-C's Radar Tracker frontend work depends on the Daily Briefing redesign being in progress
- 2-A becomes useful only after users have provided ≥15 feedback actions
