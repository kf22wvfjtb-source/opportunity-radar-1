# My Opportunities Page Design

## Overview

Replace the current "Tracking Radar" page (a flat list of starred opportunities) with a stock-watchlist-style "My Opportunities" page that provides real trend tracking: sparkline charts, signal strength history, and recent source posts.

## Design Decisions

| Decision | Choice |
|----------|--------|
| Page positioning | Replaces "Tracking Radar"; Explore page stays separate |
| Interaction model | Stock watchlist (Futu/Robinhood style) |
| List density | Rich cards (4-6 per screen) |
| Trend data | New `opportunity_snapshots` table, supports sparkline |
| Top summary | Lightweight single line |
| Filtering | Simple chips by trend_direction |
| Detail view | Reuse existing Dialog, add Trend Dynamics section |
| New signal indicator | "NEW" badge based on `last_seen_at` within 3 days |
| Notification | Page-level marking only, no push notification |

## Sidebar Changes

- "Tracking Radar" renamed to "My Opportunities"
- Route: `/tracking` -> `/my-opportunities` (keep `/tracking` redirect)
- Icon: Radar (unchanged)
- Nav items: Daily Briefing, My Opportunities, Explore, Settings

## Data Layer

### New Table: `opportunity_snapshots`

```sql
CREATE TABLE opportunity_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    opportunity_id UUID NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
    run_id UUID NOT NULL REFERENCES pipeline_runs(id) ON DELETE CASCADE,
    snapshot_date DATE NOT NULL,
    overall_score FLOAT,
    post_count INTEGER DEFAULT 0,
    total_upvotes INTEGER DEFAULT 0,
    total_comments INTEGER DEFAULT 0,
    platform_count INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (opportunity_id, run_id)
);

CREATE INDEX ix_opportunity_snapshots_opp_date
    ON opportunity_snapshots (opportunity_id, snapshot_date);
```

**Write timing**: In `pipeline.py` `_run_user_pipeline`, after Stage 3 creates/updates opportunities (before Stage 4). For each opportunity (newly created or historically matched with updated occurrence_count), write one snapshot row. Data sourced from `opportunity.data_signals` JSONB and `opportunity.overall_score`.

### New APIs

#### `GET /api/v1/opportunities/{id}/trend`

Returns snapshot history for sparkline/chart rendering.

**Query params**: `days` (default 30)

**Response**:
```json
[
  {"date": "2026-03-01", "score": 65, "post_count": 2, "upvotes": 120, "comments": 45, "platforms": 2},
  {"date": "2026-03-03", "score": 72, "post_count": 4, "upvotes": 280, "comments": 89, "platforms": 3}
]
```

#### `GET /api/v1/opportunities/{id}/source-posts`

Returns raw posts that contributed to this opportunity.

**Logic**: Read `opportunity.source_posts` (JSONB list of source_ids) -> query `RawPost WHERE source_id IN (...)` -> return sorted by `posted_at` DESC, limit 10.

**Response**:
```json
[
  {
    "source_id": "reddit-post-abc123",
    "title": "Why I switched from Jira to Linear",
    "source": "reddit",
    "community": "r/webdev",
    "score": 342,
    "num_comments": 89,
    "posted_at": "2026-03-05T14:30:00Z"
  }
]
```

### Starred API Extension

`GET /api/v1/opportunities/starred` response adds `recent_snapshots` field per opportunity (last 7 snapshots, inline via JOIN query to avoid N+1):

```json
{
  "id": "...",
  "title": "...",
  "recent_snapshots": [
    {"date": "2026-03-01", "score": 65, "post_count": 2},
    {"date": "2026-03-05", "score": 78, "post_count": 3}
  ]
}
```

### "NEW" Badge Logic

Frontend-computed: if `last_seen_at` is within the last 3 days, show "NEW" badge. No new table needed.

## Page Structure

### MyOpportunities Page

```
MyOpportunities (page)
|-- Summary line
|   |-- Text: "Tracking {n} opportunities . {r} rising . {new} new signals"
|   |-- Filter chips: [All] [Rising] [Stable] [Declining]
|
|-- Card list (OpportunityWatchCard[])
|   |-- Left: trend direction color bar (red=rising, gray=stable, green=declining)
|   |-- Body
|   |   |-- Title + score pill (color-coded)
|   |   |-- One-liner description (muted)
|   |   |-- MiniSparkline (SVG, 120x40px, last 7 snapshots)
|   |   |-- Stats row: occurrences . platforms . first seen . [NEW]
|   |-- Star icon (filled amber)
|
|-- Empty state (when 0 starred)
    |-- Radar icon
    |-- "No tracked opportunities yet"
    |-- "Star opportunities in your daily briefing to track them here"
```

**Default sort**: `last_seen_at` DESC (most recently active first).

**Filtering**: Client-side on `trend_direction` (data set is small).

### Detail Dialog Extension

Existing `OpportunityDetail` dialog gains a new "Trend Dynamics" section appended after the current content:

```
Trend Dynamics section (new)
|-- Section title with divider
|-- TrendChart (SVG area chart, full width, ~100px tall)
|   |-- Data: GET /opportunities/{id}/trend (last 14-30 days)
|   |-- X-axis: dates, Y-axis: hidden (tooltip on hover)
|   |-- Blue line + gradient fill
|-- Trend stat pills: direction . occurrences . first seen . platforms
|-- Recent Signals (RecentSignals)
    |-- Data: GET /opportunities/{id}/source-posts (top 3)
    |-- Each: platform icon . time ago . title . upvotes/comments . external link
```

## Frontend Components

### New Components

| Component | Location | Description |
|-----------|----------|-------------|
| `MyOpportunities` | `pages/MyOpportunities.tsx` | Page component, replaces TrackingRadar |
| `OpportunityWatchCard` | `components/tracking/OpportunityWatchCard.tsx` | Rich card with sparkline |
| `MiniSparkline` | `components/tracking/MiniSparkline.tsx` | SVG sparkline, 120x40, 7 data points |
| `TrendChart` | `components/tracking/TrendChart.tsx` | SVG area chart for dialog, full-width, ~100px |
| `RecentSignals` | `components/tracking/RecentSignals.tsx` | List of source posts with external links |

### Deleted Components

| Component | Reason |
|-----------|--------|
| `pages/TrackingRadar.tsx` | Replaced by MyOpportunities |
| `components/tracking/SignalCard.tsx` | Replaced by OpportunityWatchCard |

### Chart Implementation

Pure SVG, no chart library dependency:

**MiniSparkline** (card): 7 data points of `overall_score` from `recent_snapshots`. Polyline + polygon fill with blue gradient. No axes, no labels.

**TrendChart** (dialog): 14-30 data points from trend API. Polyline + area fill + circle markers on data points. X-axis date labels. Tooltip on hover shows score value.

## Backend Components

### New Files

| File | Description |
|------|-------------|
| `models/opportunity_snapshot.py` | SQLAlchemy ORM model |
| `repos/opportunity_snapshot_repo.py` | Repository with `list_by_opportunity(opp_id, days)` and `bulk_create(snapshots)` |

### Modified Files

| File | Change |
|------|--------|
| `models/__init__.py` | Import OpportunitySnapshot |
| `alembic/env.py` | Import OpportunitySnapshot for autogeneration |
| `services/pipeline.py` | Write snapshots after Stage 3 |
| `repos/opportunity_repo.py` | Extend `list_starred` to JOIN recent snapshots |
| `repos/raw_post_repo.py` | Add `get_by_source_ids(ids)` method |
| `api/v1/opportunities.py` | Add `/trend` and `/source-posts` endpoints |
| `api/deps.py` | Add OpportunitySnapshotRepo dependency |

### i18n Keys

Add to both `en.ts` and `zh.ts`:

```
myOpportunities.title: "My Opportunities" / "我的机会"
myOpportunities.summary: "Tracking {{total}} opportunities . {{rising}} rising . {{new}} new signals"
myOpportunities.filter.all / rising / stable / declining
myOpportunities.empty.title / description
myOpportunities.new: "NEW"
trend.title: "Trend Dynamics" / "趋势动态"
trend.recentSignals: "Recent Signals" / "最近信号"
trend.upvotes / comments / ago
```

## Stitch Design Reference

Project: "OpportunityRadar - My Opportunities (Stock Watchlist Style)"
- Screen 1: My Opportunities Dashboard (card list page)
- Screen 2: Opportunity Detail Modal (with trend dynamics section)
