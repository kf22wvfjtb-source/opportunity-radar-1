# Navigation & Feature Redesign — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Restructure the sidebar from 5 entries to 3 (Daily Briefing, Tracking Radar, Explore), introduce star/skip card interactions, add date picker for past briefings, build Tracking Radar page, build Explore page, add onboarding flow, and clean up deleted pages.

**Architecture:** Frontend-first approach — restructure navigation and pages first, then add backend support for new features (tracking associations, semantic search). The existing API endpoints for opportunity listing, status updates, and reports provide enough foundation for Phase 1-3. New backend endpoints needed for tracking radar health data and semantic search.

**Tech Stack:** React 19 + TypeScript, Tailwind CSS v4, shadcn/ui (Collapsible, Calendar, Accordion), FastAPI, SQLAlchemy async, PostgreSQL (pgvector for future semantic search)

**Design Doc:** `docs/plans/2026-03-03-navigation-redesign.md`

---

## Phase 1: Sidebar & Routing Foundation

### Task 1: Update sidebar navigation items

**Files:**
- Modify: `frontend/src/components/app-sidebar.tsx`
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Update i18n keys**

Add new navigation keys to both `en.ts` and `zh.ts`:

```typescript
// en.ts nav section — replace existing entries
nav: {
  mySpace: "My Space",
  dailyBriefing: "Daily Briefing",   // was "today"
  trackingRadar: "Tracking Radar",   // new
  explore: "Explore",                // replaces "history"
  settings: "Settings",
  logout: "Log out",
  notifications: "Notifications",
  // Keep old keys temporarily for backward compat during migration
  today: "Today",
  history: "History",
  dashboard: "Dashboard",
  myOpportunities: "My Opportunities",
  myReports: "My Reports",
  theme: "Toggle Theme",
}
```

```typescript
// zh.ts nav section
nav: {
  mySpace: "我的空间",
  dailyBriefing: "今日简报",
  trackingRadar: "追踪雷达",
  explore: "探索",
  settings: "设置",
  logout: "退出登录",
  notifications: "通知",
  today: "今日",
  history: "历史记录",
  dashboard: "仪表盘",
  myOpportunities: "我的机会",
  myReports: "我的报告",
  theme: "切换主题",
}
```

**Step 2: Update sidebar component**

In `app-sidebar.tsx`, replace the `mainNavItems` array:

```typescript
const mainNavItems = [
  { to: "/", icon: CalendarDays, label: t("nav.dailyBriefing") },
  { to: "/tracking", icon: Radar, label: t("nav.trackingRadar") },   // import Radar from lucide-react
  { to: "/explore", icon: Search, label: t("nav.explore") },
]
```

Remove the old items (Dashboard `/me`, My Opportunities `/me/opportunities`, My Reports `/me/reports`).

Remove theme toggle from footer (will be in Settings). Keep: NotificationBell, Settings button, User dropdown.

**Step 3: Verify sidebar renders correctly**

Run: `cd frontend && npm run dev`
Check: Sidebar shows 3 items, footer has notifications + settings + user.

**Step 4: Commit**

```bash
git add frontend/src/components/app-sidebar.tsx frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat: update sidebar navigation to 3 entries (briefing, radar, explore)"
```

---

### Task 2: Update routes in App.tsx

**Files:**
- Modify: `frontend/src/App.tsx`
- Create: `frontend/src/pages/TrackingRadar.tsx` (placeholder)
- Create: `frontend/src/pages/Explore.tsx` (placeholder)

**Step 1: Create placeholder pages**

Create `frontend/src/pages/TrackingRadar.tsx`:
```typescript
export default function TrackingRadar() {
  return <div className="p-6"><h1 className="text-2xl font-bold">Tracking Radar</h1><p className="text-muted-foreground mt-2">Coming soon...</p></div>
}
```

Create `frontend/src/pages/Explore.tsx`:
```typescript
export default function Explore() {
  return <div className="p-6"><h1 className="text-2xl font-bold">Explore</h1><p className="text-muted-foreground mt-2">Coming soon...</p></div>
}
```

**Step 2: Update App.tsx routes**

Replace the old route definitions:

```typescript
// Add lazy imports
const TrackingRadar = lazy(() => import("./pages/TrackingRadar"))
const Explore = lazy(() => import("./pages/Explore"))

// Remove lazy imports for: PersonalDashboard, MyOpportunities, MyReports

// Routes (inside <Routes>):
// Keep:
<Route path="/" element={<RequireAuth><AppLayout><Suspense fallback={<PageSkeleton />}><DailyReport /></Suspense></AppLayout></RequireAuth>} />
<Route path="/settings" element={<RequireAuth><AppLayout><Suspense fallback={<PageSkeleton />}><Settings /></Suspense></AppLayout></RequireAuth>} />

// Add new:
<Route path="/tracking" element={<RequireAuth><AppLayout><Suspense fallback={<PageSkeleton />}><TrackingRadar /></Suspense></AppLayout></RequireAuth>} />
<Route path="/explore" element={<RequireAuth><AppLayout><Suspense fallback={<PageSkeleton />}><Explore /></Suspense></AppLayout></RequireAuth>} />

// Remove old:
// /history, /me, /me/opportunities, /me/reports

// Add redirects for old URLs:
<Route path="/history" element={<Navigate to="/explore" replace />} />
<Route path="/me" element={<Navigate to="/" replace />} />
<Route path="/me/opportunities" element={<Navigate to="/tracking" replace />} />
<Route path="/me/reports" element={<Navigate to="/" replace />} />
```

**Step 3: Build check**

Run: `cd frontend && npm run build`
Expected: No errors. Old page imports still exist but are unused (will be removed in cleanup).

**Step 4: Commit**

```bash
git add frontend/src/App.tsx frontend/src/pages/TrackingRadar.tsx frontend/src/pages/Explore.tsx
git commit -m "feat: add tracking and explore routes, redirect old routes"
```

---

### Task 3: Update Command Palette

**Files:**
- Modify: `frontend/src/components/command-palette.tsx`

**Step 1: Update navigation items in command palette**

Replace old navigation items with new ones:
- "Daily Briefing" → `/`
- "Tracking Radar" → `/tracking`
- "Explore" → `/explore`
- "Settings" → `/settings`

Remove: Dashboard, My Opportunities, My Reports entries.

**Step 2: Commit**

```bash
git add frontend/src/components/command-palette.tsx
git commit -m "feat: update command palette with new navigation items"
```

---

## Phase 2: Star/Skip Card Interaction

### Task 4: Backend — Add "starred" and "skipped" status values

**Files:**
- Modify: `backend/src/app/api/v1/opportunities.py`
- Modify: `backend/src/app/repos/opportunity_repo.py`
- Create: `backend/tests/api/test_star_skip.py`

**Step 1: Write test for new status values**

Create `backend/tests/api/test_star_skip.py`:

```python
import pytest

@pytest.mark.asyncio
async def test_update_status_to_starred(client, auth_headers, sample_opportunity):
    """User can star an opportunity."""
    response = await client.patch(
        f"/api/v1/opportunities/{sample_opportunity.id}",
        json={"status": "starred"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "starred"

@pytest.mark.asyncio
async def test_update_status_to_skipped(client, auth_headers, sample_opportunity):
    """User can skip an opportunity."""
    response = await client.patch(
        f"/api/v1/opportunities/{sample_opportunity.id}",
        json={"status": "skipped"},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "skipped"
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/api/test_star_skip.py -v`
Expected: FAIL (status values not yet allowed, or test fixtures need setup)

**Step 3: Update PATCH endpoint to accept new status values**

In `backend/src/app/api/v1/opportunities.py`, the `update_opportunity_status` handler validates status. Update the allowed values:

```python
ALLOWED_STATUSES = {"new", "interested", "dismissed", "building", "starred", "skipped"}
```

Ensure "starred" creates feedback (positive signal) and "skipped" creates feedback (negative signal), similar to how "interested" and "dismissed" work.

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/api/test_star_skip.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/api/v1/opportunities.py backend/tests/api/test_star_skip.py
git commit -m "feat: add starred and skipped status values for opportunities"
```

---

### Task 5: Frontend — Star/Skip card interaction UI

**Files:**
- Modify: `frontend/src/components/briefing/HighlightCard.tsx`
- Modify: `frontend/src/components/briefing/EnhancedCard.tsx`
- Modify: `frontend/src/components/briefing/CompactRow.tsx`
- Modify: `frontend/src/api/types.ts`

**Step 1: Update Opportunity status type**

In `frontend/src/api/types.ts`, update the status comment:

```typescript
status: string; // 'new', 'starred', 'skipped' (legacy: 'interested', 'building', 'dismissed')
```

**Step 2: Create star/skip interaction in HighlightCard**

In `HighlightCard.tsx`, replace the existing action buttons (Interested/Skip/View Details) with:

- **⭐ 值得关注** button: calls `opportunityApi.updateStatus(id, "starred")` on click
  - Default state: ghost button with Star outline icon
  - Starred state: amber-filled button with "已关注 ✓", left amber border on card
  - Animation: `scale` bounce on star icon (1 → 1.2 → 1), `transition-all duration-300`

- **跳过** button: calls `opportunityApi.updateStatus(id, "skipped")` on click
  - Default state: ghost button with "跳过"
  - Skipped state: button shows "已跳过 ✓", card gets `opacity-55` class
  - Animation: `transition-opacity duration-300`

- **查看详情** button: remains, opens detail dialog

Use i18n keys: `briefing.star`, `briefing.starred`, `briefing.skip`, `briefing.skipped`

**Step 3: Apply same pattern to EnhancedCard and CompactRow**

`EnhancedCard.tsx`: Add star/skip buttons (smaller size). Same visual states.
`CompactRow.tsx`: Add star icon toggle + skip on the row. Minimal — just icon states.

For all three components:
- Track local state `actionStatus` initialized from `opportunity.status`
- Optimistic update: change UI immediately, revert on API error
- Card visual states:
  - `starred`: `border-l-2 border-amber-500` + full opacity
  - `skipped`: `opacity-55` transition
  - `new` (default): normal appearance

**Step 4: Add i18n keys**

```typescript
// en.ts
briefing: {
  star: "Worth noting",
  starred: "Noted",
  skip: "Skip",
  skipped: "Skipped",
  // ... existing keys
}

// zh.ts
briefing: {
  star: "值得关注",
  starred: "已关注",
  skip: "跳过",
  skipped: "已跳过",
}
```

**Step 5: Visual verification**

Run dev server, check DailyReport page:
- Star button → fills, card gets amber border
- Skip button → card fades
- Click again → reverts to default

**Step 6: Commit**

```bash
git add frontend/src/components/briefing/ frontend/src/api/types.ts frontend/src/i18n/
git commit -m "feat: add star/skip card interactions with visual feedback"
```

---

## Phase 3: Daily Briefing Enhancements

### Task 6: Date picker for past briefings

**Files:**
- Modify: `frontend/src/components/briefing/BriefingHeader.tsx`
- Modify: `frontend/src/pages/DailyReport.tsx`

**Step 1: Install date picker dependency (if not already)**

The shadcn Calendar component needs `react-day-picker`:
```bash
cd frontend && npx shadcn@latest add calendar popover
```

**Step 2: Add date picker to BriefingHeader**

In `BriefingHeader.tsx`, next to the date display:

```tsx
import { Calendar } from "@/components/ui/calendar"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { CalendarDays } from "lucide-react"

// Props: add onDateChange: (date: Date) => void, reportDates: string[]
// reportDates = list of dates that have reports (for dot indicators)

<Popover>
  <PopoverTrigger asChild>
    <Button variant="ghost" size="sm" className="ml-2">
      <CalendarDays className="h-4 w-4" />
    </Button>
  </PopoverTrigger>
  <PopoverContent className="w-auto p-0" align="start">
    <Calendar
      mode="single"
      selected={selectedDate}
      onSelect={(date) => onDateChange(date)}
      modifiers={{ hasReport: reportDates.map(d => new Date(d)) }}
      modifiersStyles={{ hasReport: { fontWeight: "bold" } }}
    />
    <div className="p-2 border-t">
      <Button variant="ghost" size="sm" className="w-full" onClick={() => onDateChange(new Date())}>
        {t("briefing.backToToday")}
      </Button>
    </div>
  </PopoverContent>
</Popover>
```

**Step 3: Update DailyReport to support date switching**

In `DailyReport.tsx`:
- Add `selectedDate` state (default: today)
- When date changes: call `reportApi.getByDate(formatDate(selectedDate))` instead of `reportApi.getToday()`
- Fetch report dates on mount: `reportApi.list(30, 0)` → extract dates for calendar dots
- Show "back to today" indicator when viewing past briefing

**Step 4: Add i18n keys**

```typescript
briefing: {
  backToToday: "Back to today",  // en
  backToToday: "回到今天",        // zh
  viewingPast: "Viewing briefing from {{date}}",
  viewingPast: "正在查看 {{date}} 的简报",
}
```

**Step 5: Commit**

```bash
git add frontend/src/components/briefing/BriefingHeader.tsx frontend/src/pages/DailyReport.tsx frontend/src/i18n/
git commit -m "feat: add date picker to daily briefing for viewing past reports"
```

---

### Task 7: Replace Radar Tracker with Trend Insights

**Files:**
- Create: `frontend/src/components/briefing/TrendInsights.tsx`
- Modify: `frontend/src/pages/DailyReport.tsx`
- Delete: `frontend/src/components/briefing/RadarTracker.tsx` (already deleted per git status)
- Delete: `frontend/src/hooks/use-radar-insights.ts`

**Step 1: Create TrendInsights component**

The component shows:
- Week-over-week comparison text (from report's `trend_notes`)
- Category heat bars (horizontal bars showing category distribution)
- Personal context hints (if a starred opportunity's topic appeared today)

```tsx
// TrendInsights.tsx
interface TrendInsightsProps {
  trendNotes: string | null
  categoryBreakdown: Record<string, number>  // from report.stats.categories
  starredTopics?: string[]  // categories of user's starred opportunities
}
```

For MVP: render `trend_notes` as formatted text + a simple horizontal bar chart of category counts using Tailwind width utilities. Personal context hints can be a future enhancement.

**Step 2: Replace in DailyReport.tsx**

Remove `RadarTracker` import and usage. Replace with `TrendInsights`, passing `report.trend_notes` and `report.stats?.categories`.

**Step 3: Commit**

```bash
git add frontend/src/components/briefing/TrendInsights.tsx frontend/src/pages/DailyReport.tsx
git rm frontend/src/hooks/use-radar-insights.ts 2>/dev/null; true
git commit -m "feat: replace Radar Tracker with Trend Insights module"
```

---

## Phase 4: Tracking Radar Page

### Task 8: Backend — Starred opportunities endpoint

**Files:**
- Modify: `backend/src/app/api/v1/opportunities.py` (or create new router)
- Modify: `backend/src/app/repos/opportunity_repo.py`
- Create: `backend/tests/api/test_tracking.py`

**Step 1: Add repo method for starred opportunities**

In `opportunity_repo.py`, add:

```python
async def list_starred(self, user_id: uuid.UUID, limit: int = 50, offset: int = 0) -> list[Opportunity]:
    """Get all starred opportunities for a user, ordered by most recently updated."""
    stmt = (
        select(Opportunity)
        .where(Opportunity.user_id == user_id, Opportunity.status == "starred")
        .order_by(Opportunity.last_seen_at.desc().nullslast(), Opportunity.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await self.session.execute(stmt)
    return list(result.scalars().all())
```

**Step 2: Add API endpoint**

In `opportunities.py` (or a new `tracking.py` router):

```python
@router.get("/tracking/signals")
async def list_tracked_signals(
    limit: int = 50,
    offset: int = 0,
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
):
    repo = OpportunityRepo(session)
    opportunities = await repo.list_starred(user_id, limit, offset)
    return [serialize_opportunity(o) for o in opportunities]
```

**Step 3: Write test**

```python
@pytest.mark.asyncio
async def test_list_tracked_signals(client, auth_headers):
    # Create an opportunity and star it, then verify it appears in tracking
    ...
```

**Step 4: Run test, verify pass**

**Step 5: Commit**

```bash
git add backend/src/app/api/v1/ backend/src/app/repos/opportunity_repo.py backend/tests/
git commit -m "feat: add tracking/signals endpoint for starred opportunities"
```

---

### Task 9: Frontend — Tracking Radar page

**Files:**
- Rewrite: `frontend/src/pages/TrackingRadar.tsx`
- Create: `frontend/src/components/tracking/SignalCard.tsx`
- Create: `frontend/src/components/tracking/SignalDetail.tsx`
- Create: `frontend/src/components/tracking/ChangeAlerts.tsx`
- Modify: `frontend/src/api/endpoints.ts`
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Add API endpoint**

In `endpoints.ts`:

```typescript
export const trackingApi = {
  signals: (limit = 50, offset = 0) =>
    client.get<Opportunity[]>("/tracking/signals", { params: { limit, offset } }),
}
```

**Step 2: Build SignalCard component**

Each card shows:
- Title + category + original score + tracking duration (calculated from `created_at`)
- Health status: 🟢 Active / 🟡 Quiet / 🔴 Fading (based on `last_seen_at`)
  - Active: last_seen_at within 7 days
  - Quiet: 7-14 days
  - Fading: >14 days or null
- Momentum: use `trend_direction` field (↑ rising / → stable / ↓ declining)
- Click → expands accordion detail

**Step 3: Build SignalDetail component (Accordion)**

Uses shadcn `Collapsible` or `Accordion` component. Three sections:

1. **Original Analysis**: pain_description, scores (4 dimensions), verdict
2. **Signal Trends**: placeholder for Phase 2 (for now, show `last_seen_at`, `occurrence_count`, source_platforms)
3. **Information Sources**: `first_seen_at`, `source_platforms`, `cross_platform_count`

Each section has a summary preview in the collapsed header.

**Step 4: Build ChangeAlerts component**

For MVP: show count of tracked signals. Future: show signals with recent changes.

```tsx
<div className="rounded-lg border bg-muted/50 p-4 mb-6">
  <p className="text-sm text-muted-foreground">
    {t("tracking.trackingCount", { count: signals.length })}
  </p>
</div>
```

**Step 5: Assemble TrackingRadar page**

```tsx
export default function TrackingRadar() {
  const [signals, setSignals] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    trackingApi.signals().then(res => {
      setSignals(res.data)
      setLoading(false)
    })
  }, [])

  return (
    <div className="space-y-6">
      <h1>{t("tracking.title")}</h1>
      <ChangeAlerts signals={signals} />
      {signals.map(s => <SignalCard key={s.id} opportunity={s} />)}
      {!loading && signals.length === 0 && <EmptyState />}
    </div>
  )
}
```

**Step 6: Add i18n keys**

```typescript
// en.ts
tracking: {
  title: "Tracking Radar",
  trackingCount: "Tracking {{count}} signals",
  trackingDays: "Tracking for {{days}} days",
  health: {
    active: "Active",
    quiet: "Quiet",
    fading: "Fading",
  },
  momentum: {
    rising: "Strengthening",
    stable: "Stable",
    declining: "Weakening",
  },
  sections: {
    analysis: "Original Analysis",
    trends: "Signal Trends",
    sources: "Information Sources",
  },
  empty: {
    title: "No tracked signals yet",
    description: "Star opportunities in your daily briefing to track them here.",
  },
  untrack: "Untrack",
}

// zh.ts
tracking: {
  title: "追踪雷达",
  trackingCount: "正在追踪 {{count}} 个信号",
  trackingDays: "追踪 {{days}} 天",
  health: {
    active: "活跃",
    quiet: "安静",
    fading: "衰退",
  },
  momentum: {
    rising: "增强",
    stable: "稳定",
    declining: "减弱",
  },
  sections: {
    analysis: "原始分析",
    trends: "信号趋势",
    sources: "信息来源",
  },
  empty: {
    title: "还没有追踪的信号",
    description: "在每日简报中标记 ⭐ 感兴趣的机会，它们会出现在这里。",
  },
  untrack: "取消追踪",
}
```

**Step 7: Commit**

```bash
git add frontend/src/pages/TrackingRadar.tsx frontend/src/components/tracking/ frontend/src/api/endpoints.ts frontend/src/i18n/
git commit -m "feat: build Tracking Radar page with signal cards and accordion detail"
```

---

## Phase 5: Explore Page

### Task 10: Frontend — Explore page

**Files:**
- Rewrite: `frontend/src/pages/Explore.tsx`
- Modify: `frontend/src/api/endpoints.ts`
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Design the page**

Two modes:
- **Default mode** (no search query): Shows user's starred items grouped by time
- **Search mode** (query entered): Shows search results from all opportunities

**Step 2: Build Explore page**

```tsx
export default function Explore() {
  const [query, setQuery] = useState("")
  const [results, setResults] = useState<Opportunity[]>([])
  const [starred, setStarred] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)
  const [category, setCategory] = useState<string | null>(null)
  const [timeRange, setTimeRange] = useState<string>("all") // "7d", "30d", "all"
  const debouncedQuery = useDebounce(query, 300)

  // Load starred items on mount
  useEffect(() => {
    trackingApi.signals(50).then(res => {
      setStarred(res.data)
      setLoading(false)
    })
  }, [])

  // Search when query changes
  useEffect(() => {
    if (!debouncedQuery) { setResults([]); return }
    opportunityApi.list({
      search: debouncedQuery,  // needs backend support
      category: category,
      limit: 30,
      sort_by: "overall_score",
    }).then(res => setResults(res.data))
  }, [debouncedQuery, category])

  const isSearching = query.length > 0

  return (
    <div className="space-y-6">
      {/* Large search input */}
      <div className="relative">
        <Search className="absolute left-3 top-3 h-5 w-5 text-muted-foreground" />
        <Input
          placeholder={t("explore.searchPlaceholder")}
          value={query}
          onChange={e => setQuery(e.target.value)}
          className="pl-10 h-12 text-lg"
          autoFocus
        />
      </div>

      {/* Category tags + filters (show when searching) */}
      {isSearching && <CategoryTags selected={category} onChange={setCategory} />}

      {/* Content */}
      {isSearching ? (
        <SearchResults results={results} />
      ) : (
        <StarredCollection starred={starred} loading={loading} />
      )}
    </div>
  )
}
```

**Step 3: StarredCollection component**

Groups starred items by time:
- "This week" (starred within 7 days)
- "Earlier" (older)

Uses compact row display (score + title + category + days since starred).

**Step 4: SearchResults component**

Shows results in compact rows. Starred items show ⭐ marker.

**Step 5: Add i18n keys**

```typescript
// en.ts
explore: {
  title: "Explore",
  searchPlaceholder: "Search opportunities by topic...",
  thisWeek: "This week",
  earlier: "Earlier",
  results: "{{count}} results found",
  onlyStarred: "Only starred",
  empty: {
    noStarred: "No starred opportunities yet",
    noResults: "No results found for \"{{query}}\"",
  },
}

// zh.ts
explore: {
  title: "探索",
  searchPlaceholder: "按话题搜索机会...",
  thisWeek: "本周",
  earlier: "更早",
  results: "找到 {{count}} 个结果",
  onlyStarred: "仅看已收藏",
  empty: {
    noStarred: "还没有收藏的机会",
    noResults: "没有找到与"{{query}}"相关的结果",
  },
}
```

**Step 6: Commit**

```bash
git add frontend/src/pages/Explore.tsx frontend/src/api/endpoints.ts frontend/src/i18n/
git commit -m "feat: build Explore page with search and starred collection"
```

---

## Phase 6: Onboarding Flow

### Task 11: Backend — Generate facts from onboarding

**Files:**
- Modify: `backend/src/app/api/v1/facts.py`

The existing `POST /facts` endpoint already accepts `{facts: list[str]}` and creates UserFacts with source="onboarding". This is sufficient for onboarding.

No backend changes needed. The frontend will call this endpoint with fact strings generated from user selections.

**Step 1: Verify existing endpoint handles onboarding facts**

Run: `cd backend && python -m pytest tests/ -k "fact" -v`
Expected: Existing tests pass.

---

### Task 12: Frontend — Onboarding wizard

**Files:**
- Create: `frontend/src/components/onboarding/OnboardingWizard.tsx`
- Create: `frontend/src/components/onboarding/StepRole.tsx`
- Create: `frontend/src/components/onboarding/StepGoals.tsx`
- Modify: `frontend/src/pages/DailyReport.tsx` (show wizard for new users)
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Create StepRole component (Step 1)**

Selections:
- Role (single): indie_developer, entrepreneur, freelancer, enterprise_developer
- Tech stack (multi): web_frontend, backend, fullstack, mobile, ai_ml, devops, data, design

**Step 2: Create StepGoals component (Step 2)**

Selections:
- Goal (single): side_project, startup_idea, monetize_skills, track_trends
- Interests (free text, comma-separated, optional)
- Skip button

**Step 3: Create OnboardingWizard component**

2-step wizard with progress indicator. On completion:
1. Convert selections to fact strings:
   ```
   role: "indie_developer" → "I am an indie developer"
   tech: ["web_frontend", "ai_ml"] → "My tech stack includes web frontend and AI/ML"
   goal: "side_project" → "I want to find a side project idea"
   interests: "e-commerce, devtools" → "I'm interested in e-commerce and devtools"
   ```
2. Call `factApi.create({ facts: [...factStrings] })`
3. Call `analyzeApi.trigger()` to start first analysis
4. Close wizard, DailyReport shows analysis progress

**Step 4: Integrate in DailyReport**

Currently there's an onboarding dialog that shows when `fact_count <= 2`. Replace it with the new `OnboardingWizard` that appears as a centered card on the page (not a dialog) when the user has no reports and no facts.

```tsx
// In DailyReport.tsx
const showOnboarding = !report && !loading && factCount === 0 && !isTriggering
if (showOnboarding) return <OnboardingWizard onComplete={handleTriggerAnalysis} />
```

**Step 5: Add i18n keys**

```typescript
onboarding: {
  welcome: "Welcome to Opportunity Radar",
  step1Title: "Tell us about yourself",
  step2Title: "What are you looking for?",
  role: {
    label: "Your role",
    indie_developer: "Indie Developer",
    entrepreneur: "Entrepreneur",
    freelancer: "Freelancer",
    enterprise_developer: "Enterprise Developer",
  },
  techStack: {
    label: "Your tech stack",
    web_frontend: "Web Frontend",
    backend: "Backend",
    fullstack: "Full-stack",
    mobile: "Mobile",
    ai_ml: "AI/ML",
    devops: "DevOps",
    data: "Data",
    design: "Design",
  },
  goal: {
    label: "Your goal",
    side_project: "Find a side project idea",
    startup_idea: "Find a startup opportunity",
    monetize_skills: "Monetize existing skills",
    track_trends: "Track industry trends",
  },
  interests: {
    label: "Areas you're interested in (optional)",
    placeholder: "e.g., e-commerce tools, developer productivity",
  },
  skip: "Skip",
  next: "Next",
  startAnalysis: "Start first analysis",
}
```

**Step 6: Commit**

```bash
git add frontend/src/components/onboarding/ frontend/src/pages/DailyReport.tsx frontend/src/i18n/
git commit -m "feat: add 2-step onboarding wizard for new users"
```

---

### Task 13: First analysis progress — cinematic UI

**Files:**
- Modify: `frontend/src/components/briefing/AnalysisProgress.tsx` (or create new component)

**Step 1: Enhance the existing AnalysisProgress component**

The current component already handles SSE streaming. Enhance the visual:

- Full-width card with dark background
- Large stage indicator with animated transitions between stages
- Data source icons (Reddit, HN, V2EX) with animated "sending data" particle effect (CSS animations)
- Real-time log entries scrolling (terminal-style font, monospace)
- Progress bar with percentage
- Stage names: Collecting → Filtering → Clustering → Analyzing → Generating Report

This is primarily a **visual design task**. Use the `frontend-design` skill for creative implementation. Key CSS techniques:
- `@keyframes` for pulsing radar animation
- `animate-pulse` for data source icons during collection
- `font-mono` for log entries
- `transition-all` for stage changes

**Step 2: Commit**

```bash
git add frontend/src/components/briefing/AnalysisProgress.tsx
git commit -m "feat: cinematic analysis progress UI for first-time experience"
```

---

## Phase 7: Settings Cleanup

### Task 14: Update Settings page

**Files:**
- Modify: `frontend/src/pages/Settings.tsx`

**Step 1: Remove Status tab**

Delete the Status tab content (stat cards showing total opportunities, interested count, etc.).

**Step 2: Move Radar Tracker to Personalization tab**

If there's a RadarTracker component showing how facts affect scoring, move it into the Personalization tab's layout (after MemoryManager and PersonalizationImpact).

**Step 3: Commit**

```bash
git add frontend/src/pages/Settings.tsx
git commit -m "refactor: remove Status tab from Settings, move radar visualization to Personalization"
```

---

## Phase 8: Cleanup

### Task 15: Remove old pages and imports

**Files:**
- Delete: `frontend/src/pages/PersonalDashboard.tsx`
- Delete: `frontend/src/pages/MyOpportunities.tsx`
- Delete: `frontend/src/pages/MyReports.tsx`
- Delete: `frontend/src/pages/OpportunityHistory.tsx`
- Modify: `frontend/src/App.tsx` (remove lazy imports for deleted pages)

**Step 1: Remove files**

```bash
cd frontend
rm src/pages/PersonalDashboard.tsx
rm src/pages/MyOpportunities.tsx
rm src/pages/MyReports.tsx
rm src/pages/OpportunityHistory.tsx
```

**Step 2: Clean up App.tsx**

Remove lazy imports for deleted pages. Keep redirect routes for backward compatibility.

**Step 3: Remove unused i18n keys**

In `en.ts` and `zh.ts`, remove keys that were only used by deleted pages:
- `dashboard.*`
- `myOpportunities.*`
- `myReports.*`
- `history.*` (the filter-specific keys)

Keep `nav.dashboard`, `nav.myOpportunities`, `nav.myReports`, `nav.history` temporarily (used in redirect URLs).

**Step 4: Build check**

Run: `cd frontend && npm run build`
Expected: No errors. No unused import warnings.

**Step 5: Commit**

```bash
git add -A
git commit -m "refactor: remove old pages (Dashboard, MyOpportunities, MyReports, History)"
```

---

### Task 16: Remove unused backend endpoints (optional)

**Files:**
- Modify: `backend/src/app/api/v1/` (optional cleanup)

The old `/me/stats`, `/me/trends/weekly`, `/me/trends/monthly`, `/me/trends/categories` endpoints were only used by the Dashboard page. These can be removed or kept for future use.

**Decision:** Keep for now. They don't hurt anything and might be useful for the Tracking Radar Phase 2.

**Step 1: Add deprecation comments**

```python
# DEPRECATED: Was used by PersonalDashboard page (removed in navigation redesign)
# Keep for potential Tracking Radar Phase 2 usage
```

**Step 2: Commit**

```bash
git add backend/src/app/api/v1/
git commit -m "docs: mark deprecated endpoints from removed pages"
```

---

## Phase 9: Integration Testing & Polish

### Task 17: End-to-end verification

**Step 1: Run full frontend build**

```bash
cd frontend && npm run build
```

Expected: Clean build, no errors.

**Step 2: Run backend tests**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: All tests pass.

**Step 3: Manual testing checklist**

- [ ] Sidebar shows 3 items: Daily Briefing, Tracking Radar, Explore
- [ ] Daily Briefing loads correctly with date picker
- [ ] Star/Skip actions work on all card types (Highlight, Enhanced, Compact)
- [ ] Star/Skip visual feedback is immediate and clear
- [ ] Date picker shows calendar, dots on report dates, "back to today" works
- [ ] Tracking Radar shows starred opportunities with health/momentum
- [ ] Accordion sections expand/collapse correctly
- [ ] Explore page shows starred collection by default
- [ ] Explore search returns results
- [ ] Onboarding wizard appears for new users (no facts, no reports)
- [ ] Onboarding creates facts and triggers analysis
- [ ] Analysis progress shows cinematic UI
- [ ] Settings: Status tab removed
- [ ] Old URLs redirect correctly (/history → /explore, /me → /, etc.)
- [ ] Command palette shows new navigation items
- [ ] Notifications bell still works

**Step 4: Commit any fixes**

```bash
git add -A
git commit -m "fix: integration testing fixes"
```

---

## Summary

| Phase | Tasks | Description | Key Files |
|-------|-------|-------------|-----------|
| 1 | 1-3 | Sidebar + routing foundation | app-sidebar.tsx, App.tsx |
| 2 | 4-5 | Star/Skip card interaction | opportunities.py, card components |
| 3 | 6-7 | Daily Briefing enhancements | BriefingHeader, TrendInsights |
| 4 | 8-9 | Tracking Radar page | TrackingRadar.tsx, tracking components |
| 5 | 10 | Explore page | Explore.tsx |
| 6 | 11-13 | Onboarding flow | OnboardingWizard, AnalysisProgress |
| 7 | 14 | Settings cleanup | Settings.tsx |
| 8 | 15-16 | Remove old pages | Delete 4 page files |
| 9 | 17 | Integration testing | All files |

**Total tasks:** 17
**Dependencies:** Phase 1 first (routing), then Phases 2-7 can mostly proceed in parallel, Phase 8 after all features work, Phase 9 last.
