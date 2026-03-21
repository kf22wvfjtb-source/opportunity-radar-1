# Admin Sources Management Page — Design

## Overview

A standalone `/admin/sources` page for managing data source configurations, monitoring collection status, and running test collections. Single-user (no admin role needed), accessible from the sidebar.

## Page Layout

Left-right split layout inside AppLayout:

- **Left panel**: Platform list, each row shows platform name + `active/total` count. Clicking selects platform.
- **Right panel**: Source cards for the selected platform + "Add source" button.

```
┌─ Platform List ──┐┌─ Detail Panel ──────────────┐
│ ▸ HN        3/3  ││ V2EX (3 active / 6 total)   │
│ ▸ V2EX      3/6  ││                              │
│ ▸ Reddit    0/8  ││ ┌─ Source Card ─────────────┐│
│ ▸ GitHub    2/3  ││ │ V2EX 创意          [开关] ││
│ ▸ SO        3/3  ││ │ config fields...          ││
│ ...              ││ │ last run stats...         ││
│                  ││ │ [🧪 测试] [编辑]          ││
│                  ││ └───────────────────────────┘│
│                  ││ ┌─ Source Card ─────────────┐│
│                  ││ │ ...                       ││
│                  ││ └───────────────────────────┘│
│                  ││ [+ 新增数据源]               │
└──────────────────┘└──────────────────────────────┘
```

## Source Card Design

Each card has three sections:

### Config Section
- Shows all `config` JSONB fields as key-value pairs
- Shows `identifier` and `tier`
- "Edit" button switches to inline form mode with platform-specific fields

### Last Run Section
- Time, post count, duration, status (success/error)
- Error message shown if status is "error"
- Data comes from `last_run_*` fields on Source model

### Test Collection
- "Test" button triggers a live collection with current config
- Shows inline result: status, count, duration
- Collapsible full post list (default collapsed), with max-height + scroll
- Each post: title (clickable link) + URL

## Data Model Changes

Add 5 fields to the existing `Source` model:

```python
last_run_at: DateTime(timezone=True)      # nullable
last_run_post_count: Integer              # nullable
last_run_duration_ms: Integer             # nullable
last_run_status: String(20)              # "success" | "error" | null
last_run_error: Text                     # nullable, error message
```

Pipeline updates these fields after each source collection. Test collection also updates them.

## Backend API

Three new endpoints under `/api/v1/admin/sources`:

### GET /api/v1/admin/sources
Returns all sources grouped by platform with last-run stats.

```json
{
  "platforms": [
    {
      "platform": "v2ex",
      "sources": [
        {
          "id": "uuid",
          "name": "V2EX 创意",
          "identifier": "create",
          "tier": 1,
          "is_active": true,
          "config": {"hot_limit": 100, "min_replies_to_fetch": 3},
          "last_run": {
            "at": "2026-03-04T14:30:00Z",
            "post_count": 98,
            "duration_ms": 2300,
            "status": "success",
            "error": null
          }
        }
      ]
    }
  ]
}
```

### PATCH /api/v1/admin/sources/{id}
Update source fields: `config`, `tier`, `is_active`, `name`, `identifier`.

Request body (all optional):
```json
{
  "name": "V2EX 创意",
  "identifier": "create",
  "tier": 1,
  "is_active": true,
  "config": {"hot_limit": 100}
}
```

### POST /api/v1/admin/sources/{id}/test
Trigger a test collection for a single source. Returns collected posts.

Response:
```json
{
  "status": "success",
  "post_count": 98,
  "duration_ms": 2300,
  "posts": [
    {
      "title": "有没有好用的 Mac 截图工具",
      "url": "https://www.v2ex.com/t/1234567",
      "score": 10,
      "num_comments": 5,
      "source_id": "v2ex_1234567"
    }
  ]
}
```

## Frontend Components

```
pages/AdminSources.tsx          — Page component, left-right layout
components/admin/
  PlatformList.tsx              — Left panel, platform rows with counts
  SourceCard.tsx                — Card with config/stats/test sections
  SourceConfigEditor.tsx        — Inline edit form for config fields
  TestResultPanel.tsx           — Test result display with collapsible post list
```

Route: `/admin/sources`, added to AppLayout sidebar navigation.

## Platform-Specific Config Fields

Each platform has known config fields for the editor:

| Platform | Config Fields |
|----------|--------------|
| v2ex | hot_limit, min_replies_to_fetch |
| hn | hot_limit |
| reddit | hot_limit, new_limit |
| github | hot_limit, type |
| stackoverflow | hot_limit, tags, site, min_views |
| devto | hot_limit |
| lobsters | hot_limit, pages |
| discourse | hot_limit, instance_url |
| lemmy | hot_limit, instance_url |
| juejin | hot_limit, language |
| sspai | hot_limit, language |
| rss | hot_limit, language |
| producthunt | hot_limit, min_votes |
| jike | hot_limit, language |
| freelancer | hot_limit |

The editor renders appropriate input types (number, text, select) per field.

## Non-Goals (for now)

- No admin role / permission system (single user)
- No historical run tracking (only last run)
- No Stage 1 LLM analysis in test mode (collector only)
- No bulk operations
- No source creation from scratch (use seed.py for new platforms)
