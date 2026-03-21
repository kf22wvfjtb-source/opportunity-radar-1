# Stage 4 Daily Report Redesign

**Date**: 2026-03-07
**Status**: Approved

## Problem Statement

Stage 4 (daily report generation) has several issues:

1. **`weekly_comparison` is hallucinated** — LLM generates fake `last_week` counts with no historical data access
2. **`funnel_stats` has duplicate numbers** — `pain_points_found` == `opportunities_found`, misleading funnel
3. **`executive_summary` generated but never displayed** — wasted LLM tokens
4. **Minimal data passed to LLM** — only score/title/category/pain(truncated)/target(truncated); ignores cross-platform signals, data_signals, confidence, personalization match, trend direction
5. **No personalization in report narrative** — same summary for all users
6. **`trend_notes` and `weekly_comparison` overlap with Tracking Radar** — trend info already shown per-opportunity in MyOpportunities page
7. **Dead code** — `ReportHeader.tsx` unused, replaced by `BriefingHeader`

## Design Decisions

- **Report positioning**: Intelligence briefing (macro overview), not decision assistant. Decisions happen in opportunity detail.
- **Priority**: Personalization > Cross-platform signals > Signal overview
- **Cut**: `trend_notes`, `weekly_comparison` (trends already in Tracking Radar page)
- **Keep LLM**: One call generating a single personalized briefing paragraph (3-5 sentences)
- **Funnel**: Simplify from 4-step animation to one compact stats line with real data
- **Model tier**: `standard`

## Architecture

### Data Flow

```
Pipeline Stage 3 completes
        |
        v
Fetch user narrative_summary (PreferenceRepo)
Fetch pipeline_stats from pipeline_runs table (real funnel data)
        |
        v
ReportGenerator.generate(
    opportunities,      # full data: cross-platform, match, data_signals, confidence
    user_narrative,     # user profile summary
    pipeline_stats,     # real funnel from pipeline_runs
    language,
)
        |
        v
LLM (standard tier) -> {"briefing": "..."}
        |
        v
Code computes: high/notable/low ID lists, funnel_stats
        |
        v
Save to daily_reports table
        |
        v
Frontend GET /reports/today -> BriefingHeader renders
```

### LLM Input (3 layers)

#### 1. User Profile (in system prompt, new)

From fact system's `narrative_summary`:

```
## User Profile
SaaS-focused indie developer, strong in backend and CLI tools,
interested in developer tools and B2B SaaS, not interested in
browser extensions or mobile development.
```

#### 2. Enriched Opportunity Data (upgraded)

Each opportunity formatted as:

```
1. [82 pts | high confidence] AI-Driven API Testing CLI
   Category: devtools | Pain: pain_point | Trend: new
   Platforms: reddit(5), hn(3), v2ex(1) - 3 platforms, 340+ upvotes, 89 comments
   Match: core_match (score 8.5) - Matches your CLI tools and devtools interest
   Pain: Developers tired of repetitive curl commands need AI-assisted CLI tool...
```

New fields passed (vs current):
- `source_platforms` + `cross_platform_count` (cross-platform signal strength)
- `data_signals` (upvotes, comments, post_count - real data anchors)
- `confidence_level`
- `trend_direction`
- `relevance_type` + `preference_match_score` + `preference_match_reason`
- `pain_type`
- `one_liner`

#### 3. Pipeline Statistics (upgraded, real data)

From `pipeline_runs` table:

```
Posts collected: 2847 from 5 platforms
Stage 1 passed: 320 (11.2% pass rate)
Clusters formed: 30
Opportunities analyzed: 8 (2 high, 3 notable, 3 low)
Cross-platform opportunities: 3 (appeared on 2+ platforms)
User match: 3 core_match, 2 adjacent, 3 discovery
```

### LLM Prompt

**System prompt**:

```
You are a personal opportunity analyst for an indie developer.
You write a brief morning briefing based on today's scan results
and the user's profile.

Rules:
- Write 3-5 sentences, conversational and specific
- Lead with what matters to THIS user (based on their profile)
- Highlight cross-platform signals (same pain on multiple platforms)
  -- these are the strongest market signals
- Mention specific numbers (scores, upvotes, platform count) to ground your analysis
- If nothing strongly matches the user, say so honestly -- don't hype weak signals
- End with a clear recommendation: what's worth looking at first

Write in {language}.
```

**Output**: Single JSON field:

```json
{
  "briefing": "3-5 sentence personalized briefing paragraph"
}
```

Supports `**bold**` and `\n\n` paragraph breaks within the string.

Fallback on parse failure: code-generated stats summary.

### DB Changes (Migration)

`daily_reports` table:

| Field | Action |
|-------|--------|
| `executive_summary` | Repurpose as `briefing` (rename column) |
| `briefing_intro` | Drop |
| `trend_notes` | Drop |
| `weekly_comparison` | Drop |
| `funnel_stats` | Keep, populate with real pipeline_runs data |
| `high_priority_ids` | Keep (code-computed) |
| `notable_ids` | Keep (code-computed) |
| `low_priority_ids` | Keep (code-computed) |
| `stats` | Keep |
| `source_breakdown` | Keep |

### Backend Changes

#### `stage4_report.py` (ReportGenerator)

- **Delete**: `STAGE4_SUMMARY_PROMPT`, `_categorize_opportunities` method
- **New prompt**: Accepts user profile + enriched opportunity data + pipeline stats
- **`generate()` signature**: Add `user_narrative: str`, `pipeline_stats: dict` parameters
- **`_format_opportunities`**: Output cross-platform, data_signals, match info, confidence, pain_type, one_liner
- **Output**: From 4 fields to 1 field (`briefing`)
- **`funnel_stats`**: Built from `pipeline_stats` parameter, no longer computed locally with fake data
- **Tier categorization**: Keep as pure code (high >= 70, notable 40-69, low < 40)

#### `pipeline.py` (caller)

Pass additional data to Stage 4:
- `user_narrative`: from `PreferenceRepo.get_profile()` -> `narrative_summary`
- `pipeline_stats`: from `PipelineRunRepo` -> current run's real funnel data

#### `api/v1/reports.py`

- `_hydrate_report`: Remove `trend_notes`, `weekly_comparison`, `briefing_intro` from response; add `briefing`
- Simplify translation logic (fewer fields to translate)

### Frontend Changes

#### `BriefingHeader.tsx` (rewrite)

Before:
- Date + title line
- `briefing_intro` as plain text
- 4-step funnel animation (`AnimatedStat` x4 + `FlowArrow` x3)

After:
- Date + compact stats in one line: `3月7日 · 2,847帖/5平台 · 8机会 · 2高优 [运行分析]`
- `briefing` rendered with `**bold**` and paragraph support (reuse `renderTrendText` logic from TrendInsights before deleting it)

Delete: `AnimatedStat`, `FlowArrow`, `useAnimatedNumber` — all removed.

Stats data source: `funnel_stats` (now populated with real pipeline_runs data).

#### Delete components

- `TrendInsights.tsx` — entire component (trend_notes + weekly_comparison gone)
- `ReportHeader.tsx` — dead code, already replaced by BriefingHeader

#### `DailyReport.tsx`

- Remove `<TrendInsights>` section
- Update BriefingHeader props: `briefingIntro` -> `briefing`
- Remove weekly_comparison and trend_notes from types/usage

#### `api/types.ts`

Update `DailyReport` type: remove `trend_notes`, `weekly_comparison`, `briefing_intro`; add `briefing`.

### Tests

- `test_stage4.py`: Rewrite all tests for new prompt, input, and output format
- Remove weekly_comparison and trend_notes assertions
- Test: enriched opportunity formatting, user narrative injection, pipeline_stats passthrough, fallback on LLM failure, empty opportunities case
