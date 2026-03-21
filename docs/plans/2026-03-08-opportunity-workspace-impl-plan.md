# Opportunity Workspace Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the My Opportunities detail Dialog with a full-page workspace at `/my-opportunities/:id`, splitting content into 3 tabs: Action Guide (default), Opportunity Details, Trend Dynamics.

**Architecture:** New route + page component (`OpportunityWorkspace`) with 3 tab sub-components. One new backend endpoint (`GET /opportunities/{id}/delta`) computes changes since last view. Source-posts endpoint enhanced with `url` field. Recharts added for trend chart. Existing `OpportunityDetail` component (used by Daily Report Dialog) is left untouched.

**Tech Stack:** React + TypeScript + Tailwind + shadcn/ui Tabs, FastAPI, Recharts (new dependency)

**Design doc:** `docs/plans/2026-03-08-opportunity-workspace-design.md`

---

## Task 1: Backend — Add `get_last_view` to InteractionRepo

**Files:**
- Modify: `backend/src/app/repos/interaction_repo.py`
- Test: `backend/tests/repos/test_interaction_repo.py`

**Step 1: Write the failing test**

```python
# In backend/tests/repos/test_interaction_repo.py (append)

@pytest.mark.asyncio
async def test_get_last_view(db_session, test_user):
    """get_last_view returns the most recent 'view' interaction timestamp."""
    repo = InteractionRepo(db_session)
    opp_id = uuid.uuid4()

    # No views yet → None
    result = await repo.get_last_view(test_user.id, opp_id)
    assert result is None

    # Create a view interaction
    await repo.create(test_user.id, opp_id, "view")
    result = await repo.get_last_view(test_user.id, opp_id)
    assert result is not None

    # Create a second view — should return the latest
    import asyncio
    await asyncio.sleep(0.01)
    await repo.create(test_user.id, opp_id, "view")
    result2 = await repo.get_last_view(test_user.id, opp_id)
    assert result2 >= result

    # Other actions don't count
    other_opp = uuid.uuid4()
    await repo.create(test_user.id, other_opp, "dwell")
    assert await repo.get_last_view(test_user.id, other_opp) is None
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/repos/test_interaction_repo.py::test_get_last_view -v`
Expected: FAIL — `AttributeError: 'InteractionRepo' object has no attribute 'get_last_view'`

**Step 3: Write minimal implementation**

Add to `backend/src/app/repos/interaction_repo.py` after the `get_since` method:

```python
async def get_last_view(
    self, user_id: uuid.UUID, opportunity_id: uuid.UUID
) -> datetime | None:
    """Return the timestamp of the user's most recent 'view' of this opportunity."""
    stmt = (
        select(UserInteraction.created_at)
        .where(
            UserInteraction.user_id == user_id,
            UserInteraction.opportunity_id == opportunity_id,
            UserInteraction.action == "view",
        )
        .order_by(UserInteraction.created_at.desc())
        .limit(1)
    )
    result = await self.session.execute(stmt)
    row = result.scalar_one_or_none()
    return row
```

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/repos/test_interaction_repo.py::test_get_last_view -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/repos/interaction_repo.py backend/tests/repos/test_interaction_repo.py
git commit -m "feat: add get_last_view to InteractionRepo"
```

---

## Task 2: Backend — Delta API endpoint

**Files:**
- Modify: `backend/src/app/api/v1/opportunities.py` (add endpoint)
- Modify: `backend/src/app/api/deps.py` (already has `get_interaction_repo`)
- Test: `backend/tests/api/test_opportunity_delta.py`

**Step 1: Write the failing test**

```python
# backend/tests/api/test_opportunity_delta.py
import pytest
import uuid
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient


@pytest.mark.asyncio
async def test_delta_no_previous_view(async_client: AsyncClient, auth_headers, sample_opportunity):
    """First view returns all-null delta."""
    resp = await async_client.get(
        f"/api/v1/opportunities/{sample_opportunity.id}/delta",
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["last_viewed_at"] is None
    assert data["new_posts"] is None
    assert data["heat_change_pct"] is None
    assert data["new_platforms"] is None
    assert data["score_change"] is None


@pytest.mark.asyncio
async def test_delta_with_previous_view(
    async_client: AsyncClient, auth_headers, sample_opportunity, db_session
):
    """After recording a view and changing data, delta reflects changes."""
    from app.repos.interaction_repo import InteractionRepo
    from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo
    from app.models.opportunity_snapshot import OpportunitySnapshot
    from datetime import date, timedelta

    # Record a view interaction
    interaction_repo = InteractionRepo(db_session)
    await interaction_repo.create(
        user_id=sample_opportunity.user_id,
        opportunity_id=sample_opportunity.id,
        action="view",
    )

    # Create "before" snapshot (yesterday)
    yesterday = date.today() - timedelta(days=1)
    snap_before = OpportunitySnapshot(
        opportunity_id=sample_opportunity.id,
        run_id=None,
        snapshot_date=yesterday,
        overall_score=85,
        post_count=10,
        total_upvotes=100,
        total_comments=30,
        platform_count=2,
    )
    db_session.add(snap_before)

    # Create "after" snapshot (today)
    snap_after = OpportunitySnapshot(
        opportunity_id=sample_opportunity.id,
        run_id=None,
        snapshot_date=date.today(),
        overall_score=90,
        post_count=15,
        total_upvotes=180,
        total_comments=50,
        platform_count=3,
    )
    db_session.add(snap_after)
    await db_session.commit()

    resp = await async_client.get(
        f"/api/v1/opportunities/{sample_opportunity.id}/delta",
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["last_viewed_at"] is not None
    assert data["new_posts"] == 5  # 15 - 10
    assert data["score_change"] == 5  # 90 - 85


@pytest.mark.asyncio
async def test_delta_404_for_other_user(async_client: AsyncClient, auth_headers):
    """Non-existent opportunity returns 404."""
    resp = await async_client.get(
        f"/api/v1/opportunities/{uuid.uuid4()}/delta",
        headers=auth_headers,
    )
    assert resp.status_code == 404
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/api/test_opportunity_delta.py -v`
Expected: FAIL — 404 (endpoint doesn't exist)

**Step 3: Write minimal implementation**

Add to `backend/src/app/api/v1/opportunities.py` before the `get_opportunity` route (route order matters — parameterized routes should come after fixed paths):

```python
from app.api.deps import get_interaction_repo
from app.repos.interaction_repo import InteractionRepo

# ... (add to existing imports)

@router.get("/{opportunity_id}/delta")
async def get_opportunity_delta(
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
    snapshot_repo: OpportunitySnapshotRepo = Depends(get_opportunity_snapshot_repo),
    interaction_repo: InteractionRepo = Depends(get_interaction_repo),
):
    """Get changes since the user's last view of this opportunity."""
    opp = await repo.get_by_id_for_user(opportunity_id, user_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    last_viewed_at = await interaction_repo.get_last_view(user_id, opportunity_id)

    if not last_viewed_at:
        return {
            "new_posts": None,
            "heat_change_pct": None,
            "new_platforms": None,
            "score_change": None,
            "last_viewed_at": None,
        }

    # Get snapshots: closest before last_view and most recent
    snapshots = await snapshot_repo.list_by_opportunity(opportunity_id, days=90)
    if len(snapshots) < 2:
        return {
            "new_posts": None,
            "heat_change_pct": None,
            "new_platforms": None,
            "score_change": None,
            "last_viewed_at": last_viewed_at.isoformat(),
        }

    latest = snapshots[-1]  # most recent (list is date-ascending)
    # Find closest snapshot before last_viewed_at
    view_date = last_viewed_at.date()
    baseline = snapshots[0]
    for s in snapshots:
        if s.snapshot_date <= view_date:
            baseline = s
        else:
            break

    # Compute deltas
    new_posts = (latest.post_count or 0) - (baseline.post_count or 0)
    old_heat = (baseline.total_upvotes or 0) + (baseline.total_comments or 0)
    new_heat = (latest.total_upvotes or 0) + (latest.total_comments or 0)
    heat_change_pct = round(((new_heat - old_heat) / old_heat * 100) if old_heat > 0 else 0, 1)
    score_change = round((latest.overall_score or 0) - (baseline.overall_score or 0), 1)

    # Platform diff from opportunity's source_platforms vs what it was
    # (snapshots only track platform_count, not names — use current opp data)
    new_platform_count = (latest.platform_count or 0) - (baseline.platform_count or 0)
    new_platforms = []
    if new_platform_count > 0 and opp.source_platforms:
        # We can't know exact names from snapshots alone; return count hint
        new_platforms = [f"+{new_platform_count} platforms"]

    return {
        "new_posts": max(new_posts, 0),
        "heat_change_pct": heat_change_pct,
        "new_platforms": new_platforms if new_platforms else None,
        "score_change": score_change,
        "last_viewed_at": last_viewed_at.isoformat(),
    }
```

**Step 4: Run test and iterate**

Run: `cd backend && python -m pytest tests/api/test_opportunity_delta.py -v`
Expected: PASS (may need to adjust test fixtures to match existing test patterns — check `conftest.py` for `sample_opportunity`, `auth_headers` etc.)

**Step 5: Commit**

```bash
git add backend/src/app/api/v1/opportunities.py backend/tests/api/test_opportunity_delta.py
git commit -m "feat: add delta API endpoint for opportunity changes since last view"
```

---

## Task 3: Backend — Add `url` to source-posts response

**Files:**
- Modify: `backend/src/app/api/v1/opportunities.py:161-172`

**Step 1: Write the failing test**

```python
# Add to an existing test file or create backend/tests/api/test_opportunity_source_posts.py

@pytest.mark.asyncio
async def test_source_posts_includes_url(async_client, auth_headers, sample_opportunity_with_posts):
    resp = await async_client.get(
        f"/api/v1/opportunities/{sample_opportunity_with_posts.id}/source-posts",
        headers=auth_headers,
    )
    assert resp.status_code == 200
    posts = resp.json()
    assert len(posts) > 0
    assert "url" in posts[0]
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/api/test_opportunity_source_posts.py::test_source_posts_includes_url -v`
Expected: FAIL — `assert "url" in posts[0]`

**Step 3: Add `url` field to response**

In `backend/src/app/api/v1/opportunities.py`, modify the source-posts serialization (line 161-172):

```python
    return [
        {
            "source_id": p.source_id,
            "title": p.title,
            "url": p.url,
            "source": p.source,
            "community": p.community,
            "score": p.score,
            "num_comments": p.num_comments,
            "posted_at": p.posted_at.isoformat() if p.posted_at else None,
        }
        for p in posts
    ]
```

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/api/test_opportunity_source_posts.py -v`

**Step 5: Commit**

```bash
git add backend/src/app/api/v1/opportunities.py backend/tests/api/test_opportunity_source_posts.py
git commit -m "feat: include url field in source-posts response"
```

---

## Task 4: Frontend — Install recharts + add types

**Files:**
- Modify: `frontend/package.json` (via npm install)
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/api/endpoints.ts`

**Step 1: Install recharts**

```bash
cd frontend && npm install recharts
```

**Step 2: Add `OpportunityDelta` type**

Append to `frontend/src/api/types.ts`:

```typescript
export interface OpportunityDelta {
  new_posts: number | null;
  heat_change_pct: number | null;
  new_platforms: string[] | null;
  score_change: number | null;
  last_viewed_at: string | null;
}
```

**Step 3: Update `SourcePost` type to include `url`**

In `frontend/src/api/types.ts`, modify the `SourcePost` interface (line 122-130):

```typescript
export interface SourcePost {
  source_id: string;
  title: string;
  url: string | null;
  source: string;
  community: string;
  score: number;
  num_comments: number;
  posted_at: string | null;
}
```

**Step 4: Add `getDelta` to API endpoints**

In `frontend/src/api/endpoints.ts`, add to `opportunityApi` object (after `getSourcePosts`):

```typescript
  getDelta: (id: string) =>
    api.get<OpportunityDelta>(`/opportunities/${id}/delta`),
```

Add `OpportunityDelta` to the imports from `"./types"`.

**Step 5: Commit**

```bash
cd frontend && git add package.json package-lock.json src/api/types.ts src/api/endpoints.ts
git commit -m "feat: add recharts, OpportunityDelta type, and getDelta endpoint"
```

---

## Task 5: Frontend — Add route and OpportunityWorkspace page shell

**Files:**
- Create: `frontend/src/pages/OpportunityWorkspace.tsx`
- Modify: `frontend/src/App.tsx:134-142`
- Modify: `frontend/src/pages/MyOpportunities.tsx`

**Step 1: Create page shell**

```tsx
// frontend/src/pages/OpportunityWorkspace.tsx
import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ArrowLeft, Star } from "lucide-react";
import { opportunityApi, meApi } from "@/api/endpoints";
import type {
  Opportunity,
  OpportunitySnapshot,
  OpportunityDelta,
  SourcePost,
} from "@/api/types";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { interactionApi } from "@/api/endpoints";

export default function OpportunityWorkspace() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { t } = useTranslation();

  const [opp, setOpp] = useState<Opportunity | null>(null);
  const [trend, setTrend] = useState<OpportunitySnapshot[]>([]);
  const [sourcePosts, setSourcePosts] = useState<SourcePost[]>([]);
  const [delta, setDelta] = useState<OpportunityDelta | null>(null);
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;

    const load = async () => {
      setLoading(true);
      try {
        const [oppRes, trendRes, postsRes, deltaRes, noteRes] =
          await Promise.all([
            opportunityApi.get(id),
            opportunityApi.getTrend(id),
            opportunityApi.getSourcePosts(id),
            opportunityApi.getDelta(id),
            meApi.getNote(id),
          ]);
        setOpp(oppRes.data);
        setTrend(trendRes.data);
        setSourcePosts(postsRes.data);
        setDelta(deltaRes.data);
        setNote(noteRes.data?.content || "");
      } catch (e: any) {
        setError(e.response?.status === 404 ? "Opportunity not found" : "Failed to load");
      } finally {
        setLoading(false);
      }
    };

    load();

    // Record view interaction
    interactionApi.record({ opportunity_id: id, action: "view" });
  }, [id]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-primary" />
      </div>
    );
  }

  if (error || !opp) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-4">
        <p className="text-muted-foreground">{error || "Not found"}</p>
        <Button variant="outline" onClick={() => navigate("/my-opportunities")}>
          {t("common.back", "返回")}
        </Button>
      </div>
    );
  }

  const handleStatusUpdate = async (status: string) => {
    const res = await opportunityApi.updateStatus(opp.id, status);
    setOpp(res.data);
  };

  return (
    <div className="max-w-[960px] mx-auto">
      {/* Back navigation */}
      <button
        onClick={() => navigate("/my-opportunities")}
        className="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground transition-colors mb-6"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("opportunities.backToList", "返回我的机会")}
      </button>

      {/* Hero header */}
      <WorkspaceHeader opp={opp} onStatusUpdate={handleStatusUpdate} />

      {/* Delta banner */}
      {delta && <DeltaBanner delta={delta} />}

      {/* Tabs */}
      <Tabs defaultValue="action" className="mt-6">
        <TabsList className="w-full justify-start bg-transparent border-b rounded-none p-0 h-auto">
          <TabsTrigger
            value="action"
            className="rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent px-6 py-3"
          >
            {t("workspace.actionGuide", "行动指南")}
          </TabsTrigger>
          <TabsTrigger
            value="detail"
            className="rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent px-6 py-3"
          >
            {t("workspace.oppDetail", "机会详情")}
          </TabsTrigger>
          <TabsTrigger
            value="trend"
            className="rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent px-6 py-3"
          >
            {t("workspace.trendDynamics", "趋势动态")}
            {delta?.new_posts && delta.new_posts > 0 && (
              <Badge variant="secondary" className="ml-2 text-xs">
                +{delta.new_posts}
              </Badge>
            )}
          </TabsTrigger>
        </TabsList>

        <TabsContent value="action" className="mt-6">
          <ActionGuideTab opp={opp} note={note} setNote={setNote} />
        </TabsContent>
        <TabsContent value="detail" className="mt-6">
          <OpportunityInfoTab opp={opp} />
        </TabsContent>
        <TabsContent value="trend" className="mt-6">
          <TrendDynamicsTab
            opp={opp}
            trend={trend}
            sourcePosts={sourcePosts}
            lastViewedAt={delta?.last_viewed_at || null}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
```

The sub-components `WorkspaceHeader`, `DeltaBanner`, `ActionGuideTab`, `OpportunityInfoTab`, `TrendDynamicsTab` will be created in Tasks 6-10.

**Step 2: Add route in App.tsx**

After the `/my-opportunities` route (line 142), add:

```tsx
<Route
  path="/my-opportunities/:id"
  element={
    <RequireAuth>
      <AppLayout>
        <OpportunityWorkspace />
      </AppLayout>
    </RequireAuth>
  }
/>
```

Add the lazy import at the top with other page imports:
```tsx
const OpportunityWorkspace = lazy(() => import("./pages/OpportunityWorkspace"));
```

**Step 3: Update MyOpportunities — replace Dialog with navigate**

In `frontend/src/pages/MyOpportunities.tsx`:
- Remove the `Dialog` import and the `OpportunityDetail` import
- Remove the entire Dialog block (lines ~132-144)
- Change the card click handler from `setSelectedId(opp.id)` to `navigate(`/my-opportunities/${opp.id}`)`
- Add `const navigate = useNavigate()` if not already present
- Remove `selectedId` / `selectedOpp` state if only used for the Dialog

**Step 4: Commit**

```bash
git add frontend/src/pages/OpportunityWorkspace.tsx frontend/src/App.tsx frontend/src/pages/MyOpportunities.tsx
git commit -m "feat: add OpportunityWorkspace page shell with routing"
```

---

## Task 6: Frontend — WorkspaceHeader component

**Files:**
- Create: `frontend/src/components/workspace/WorkspaceHeader.tsx`

Contains: score ring, title, one_liner, tags row, tracking button.

Receives props: `{ opp: Opportunity, onStatusUpdate: (status: string) => void }`

Tags to display: `category`, `pain_type`, `trend_direction` (with arrow icon), `estimated_effort`, `relevance_type`, platform badges from `source_platforms` keys.

Tracking button: shows "追踪中" (starred) or "加入追踪" based on `opp.status`. Calls `onStatusUpdate("starred")` or `onStatusUpdate("new")` to toggle.

**Commit:** `git commit -m "feat: add WorkspaceHeader component"`

---

## Task 7: Frontend — DeltaBanner component

**Files:**
- Create: `frontend/src/components/workspace/DeltaBanner.tsx`

Receives props: `{ delta: OpportunityDelta }`

If `delta.last_viewed_at` is null, show "首次查看此机会" with a subtle info style.

Otherwise, horizontal row showing:
- `+{new_posts} 条新讨论` (if new_posts > 0)
- `热度 ↑/↓ {heat_change_pct}%` (if non-zero, green for positive, red for negative)
- `新增 {new_platforms.join(", ")}` (if non-empty)
- `得分 {score_change > 0 ? "+" : ""}{score_change}` (if non-zero)

Items separated by vertical dividers. Use `text-emerald-400` for positive, `text-red-400` for negative.

**Commit:** `git commit -m "feat: add DeltaBanner component"`

---

## Task 8: Frontend — ActionGuideTab component

**Files:**
- Create: `frontend/src/components/workspace/ActionGuideTab.tsx`

Receives props: `{ opp: Opportunity, note: string, setNote: (v: string) => void }`

Sections:
1. **Match reason** — purple tinted card showing `opp.preference_match_reason` (skip if empty)
2. **Action plan** — 2×2 grid of `opp.action_plan` fields (bird_in_hand / first_move / validation_experiment / affordable_loss). Each card has a colored left border and icon. If `action_plan` is null, show placeholder text.
3. **Feasibility snapshot** — 3-col grid: `technical_complexity`, `estimated_effort`, `mvp_scope` below
4. **Notes** — textarea with debounced auto-save (1.5s) calling `meApi.upsertNote(opp.id, content)`. Use `useRef` for debounce timer.

**Commit:** `git commit -m "feat: add ActionGuideTab with action plan and notes"`

---

## Task 9: Frontend — OpportunityInfoTab component

**Files:**
- Create: `frontend/src/components/workspace/OpportunityInfoTab.tsx`

Receives props: `{ opp: Opportunity }`

Uses shadcn `Collapsible` (or a simple useState toggle) for collapsible sections.

Sections:
1. **Pain analysis** (default open) — `pain_description`, `user_voices` list (quote + source), metadata row
2. **Data signals** (default open) — 4-stat horizontal cards from `data_signals`
3. **Market analysis** (default collapsed) — `market_assessment`, `target_user`, `willingness_to_pay`, `market_size_hint`
4. **Competitors** (default collapsed) — table from `competitors` array, `competitive_landscape`, `differentiation_angle`
5. **Monetization** (default collapsed) — `monetization_model`, `pricing_reference`, `revenue_potential`
6. **Scores** (default open) — 7 horizontal score bars + expandable `scoring_reasoning`

**Commit:** `git commit -m "feat: add OpportunityInfoTab with collapsible sections"`

---

## Task 10: Frontend — TrendDynamicsTab component

**Files:**
- Create: `frontend/src/components/workspace/TrendDynamicsTab.tsx`

Receives props: `{ opp: Opportunity, trend: OpportunitySnapshot[], sourcePosts: SourcePost[], lastViewedAt: string | null }`

Sections:
1. **Signal stats** — 4-card horizontal grid: post_count, total_upvotes, total_comments, platform_count from `opp.data_signals`
2. **Trend chart** — Recharts `BarChart` with `trend` data. X: date, Y: post_count (bars) or upvotes. Today's bar highlighted amber. Simple responsive wrapper.
3. **Source post timeline** — vertical timeline layout. Each post: date label, title (linked to `url`), source platform, score, comments. Posts with `posted_at > lastViewedAt` marked as "新增" with amber highlight.
4. **Platform distribution** — grid of platform cards from `opp.source_platforms`, showing count per platform.

**Commit:** `git commit -m "feat: add TrendDynamicsTab with recharts and timeline"`

---

## Task 11: Frontend — i18n keys

**Files:**
- Modify: `frontend/src/i18n/zh.ts`
- Modify: `frontend/src/i18n/en.ts`

Add keys used across workspace components:

```
workspace.actionGuide: "行动指南" / "Action Guide"
workspace.oppDetail: "机会详情" / "Opportunity Details"
workspace.trendDynamics: "趋势动态" / "Trend Dynamics"
workspace.sinceLastView: "自上次查看" / "Since last view"
workspace.firstView: "首次查看此机会" / "First time viewing"
workspace.newDiscussions: "条新讨论" / "new discussions"
workspace.heatChange: "热度" / "Heat"
workspace.scoreChange: "得分" / "Score"
workspace.tracking: "追踪中" / "Tracking"
workspace.startTracking: "加入追踪" / "Start Tracking"
workspace.trackedSince: "追踪于" / "Tracked since"
workspace.matchReason: "为你推荐的理由" / "Why this matches you"
workspace.actionPlan: "行动方案" / "Action Plan"
workspace.birdInHand: "手中的鸟" / "Bird in Hand"
workspace.firstMove: "第一步行动" / "First Move"
workspace.validationExperiment: "验证实验" / "Validation Experiment"
workspace.affordableLoss: "可承受损失" / "Affordable Loss"
workspace.feasibility: "可行性快照" / "Feasibility"
workspace.techComplexity: "技术复杂度" / "Tech Complexity"
workspace.mvpEstimate: "MVP 预估" / "MVP Estimate"
workspace.myNotes: "我的笔记" / "My Notes"
workspace.notesPlaceholder: "记录你的想法、进展、下一步计划..." / "Record your thoughts, progress, next steps..."
workspace.notesHint: "笔记仅自己可见，自动保存" / "Notes are private, auto-saved"
workspace.noActionPlan: "该机会暂无行动方案，下次分析时将自动生成" / "No action plan yet. Will be generated in next analysis."
workspace.painAnalysis: "痛点分析" / "Pain Analysis"
workspace.dataSignals: "数据信号" / "Data Signals"
workspace.marketAnalysis: "市场分析" / "Market Analysis"
workspace.competitors: "竞品分析" / "Competitors"
workspace.monetization: "变现模型" / "Monetization"
workspace.scores: "维度评分" / "Dimension Scores"
workspace.trendChart: "讨论热度趋势" / "Discussion Trend"
workspace.sourceTimeline: "源帖时间线" / "Source Post Timeline"
workspace.platformDistribution: "平台分布" / "Platform Distribution"
workspace.newLabel: "新增" / "NEW"
```

**Commit:** `git commit -m "feat: add workspace i18n keys for zh and en"`

---

## Task 12: Integration test — full page flow

**Step 1: Manual smoke test**

1. Run backend: `cd backend && uvicorn app.main:app --reload --app-dir src`
2. Run frontend: `cd frontend && npm run dev`
3. Navigate to My Opportunities, click an opportunity card
4. Verify: URL changes to `/my-opportunities/{uuid}`
5. Verify: Page loads with 3 tabs, "行动指南" active by default
6. Verify: Delta banner shows (or "首次查看")
7. Verify: Switch tabs — all 3 render content
8. Verify: Notes save (type something, refresh page, verify persisted)
9. Verify: Back button returns to list
10. Verify: Browser back/forward works
11. Verify: Daily Report dialog still works (unchanged)

**Step 2: Run full test suites**

```bash
cd backend && python -m pytest tests/ -v --tb=short
cd frontend && npm run build  # type-check + build
```

**Step 3: Final commit**

```bash
git commit -m "feat: complete opportunity workspace with tabbed detail view"
```
