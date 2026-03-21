# Analysis Progress Redesign: Deep Research Style

## Goal

Replace the minimal progress bar with a Deep Research-style analysis experience that shows real-time information flow, making users feel AI is actively working for them. Extend this to the landing page with a pre-computed demo replay.

## User Journey

```
Landing Page (unauthenticated)
  → "体验 AI 分析" CTA
  → AnalysisProgress replay mode (5-8s animation with pre-computed data)
  → Show 3-5 curated opportunity cards from demo report
  → CTA: "注册获得你自己的定制分析"
  → Register

Today Page (authenticated, first visit)
  → Auto-trigger first analysis (no extra button click needed)
  → AnalysisProgress live mode (real SSE stream, 1-3 minutes)
  → Full report with all tiers

Today Page (authenticated, re-analysis)
  → Click "运行分析" button
  → Same live mode experience
```

## Phase 1: AnalysisProgress Component + Backend SSE Enhancement

### Backend: Enrich SSE progress events

Current event structure: `{stage, detail, current, total}`

Enhanced structure adds optional `items` array:

```python
{
    "stage": "analyzing",
    "detail": "Deep analyzing clusters",
    "current": 3,
    "total": 12,
    "items": [
        {"status": "done", "label": "CI/CD 原子操作库", "meta": "57 分"},
        {"status": "done", "label": "AI 遗留库现代化", "meta": "54 分"},
        {"status": "active", "label": "移动创意捕捉工具"},
    ]
}
```

Items by stage:

| Stage | items content |
|-------|--------------|
| collecting | Each source: `{label: "Reddit/SideProject", meta: "12 posts", status: "done"}` |
| filtering | No items during (too fast). On complete: summary in detail field. |
| clustering | On complete: cluster names `{label: "CI/CD 工具改进", meta: "8 posts"}` |
| analyzing | Each completed cluster + current active one |
| report | No items (indeterminate, typically <5s) |

Files to modify:
- `backend/src/app/services/pipeline.py` — add items to progress callbacks
- `backend/src/app/api/v1/analyze.py` — pass through items in SSE events (already transparent, just dict)

### Frontend: AnalysisProgress component

New component: `frontend/src/components/AnalysisProgress.tsx`

Layout:
```
┌─────────────────────────────────────────────────────┐
│  ✓ 采集  ·  3 个来源  ·  68 篇帖子               2s │  collapsed
│─────────────────────────────────────────────────────│
│  ✓ 过滤  ·  68 → 42 篇有效痛点                   8s │  collapsed
│─────────────────────────────────────────────────────│
│  ◎ 深度分析                                   3/12  │  expanded
│   ┊ ✓ CI/CD 原子操作库 · 57 分                      │
│   ┊ ✓ AI 遗留库现代化 · 54 分                       │
│   ┊ ◎ 移动创意捕捉工具 · 分析中...                   │
│   ┊                                                  │
│   ▓▓▓▓▓▓▓▓░░░░░░░░░░░░░ 25%                        │
│─────────────────────────────────────────────────────│
│  ○ 生成报告                                         │  pending
└─────────────────────────────────────────────────────┘
```

Interaction rules:
- Active stage: auto-expanded, shows items list + progress bar
- Completed stage: auto-collapsed to one-line summary, click to expand
- Pending stage: gray, single line
- Items: max 5 visible, fade-in animation on new items
- Active item: pulse animation
- Left vertical line connecting stages (timeline feel)
- Stage icons: ○ pending → ◎ active (pulse) → ✓ done (green)

Props:
```typescript
interface AnalysisProgressProps {
  mode: "live" | "replay";
  // live mode: receives real-time updates
  progress: ProgressInfo | null;
  triggering: boolean;
  // replay mode: pre-computed data, timer-driven
  replayData?: DemoReplayData;
  onReplayComplete?: () => void;
}
```

Files to modify:
- New: `frontend/src/components/AnalysisProgress.tsx`
- Modify: `frontend/src/pages/DailyReport.tsx` — use new component
- Modify: `frontend/src/i18n/zh.ts` and `en.ts` — new keys

## Phase 2: Landing Page Demo Experience

### Backend: Demo report API

New endpoint: `GET /api/v1/reports/demo` (no auth required)

Returns today's pre-computed public report (subset: executive_summary, top 3-5 opportunities, stats). Data source: daily scheduled analysis result marked as `is_demo=true`, or a dedicated table/flag.

Files:
- `backend/src/app/api/v1/reports.py` — new endpoint
- `backend/src/app/services/pipeline.py` — after daily run, save a demo snapshot

### Frontend: Landing page integration

- New section in Landing page below hero: "分析体验区"
- CTA button triggers replay animation using AnalysisProgress in replay mode
- After replay completes, fade-in curated opportunity cards + executive summary
- Bottom CTA: "注册获得你自己的定制分析"

Files:
- New: `frontend/src/components/landing/demo-section.tsx`
- Modify: `frontend/src/pages/Landing.tsx`

## Phase 3: Auto-trigger on First Registration

- After registration redirect to `/`, detect "first visit" (no prior reports)
- Auto-call `connectToStream()` instead of showing empty state with button
- User lands directly into the live analysis experience

Files:
- Modify: `frontend/src/pages/DailyReport.tsx` — auto-trigger logic in the no-report state

## Not Changing

- Pipeline stage internals (stage1-4 analyzers)
- SSE connection/reconnection mechanism
- ProgressInfo base fields (stage/detail/current/total) — fully backward compatible
- Auth flow
