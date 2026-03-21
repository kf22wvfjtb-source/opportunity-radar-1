# My Opportunities Page Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the flat "Tracking Radar" page with a stock-watchlist-style "My Opportunities" page featuring sparkline trend charts, source post tracing, and real-time signal indicators.

**Architecture:** New `opportunity_snapshots` table captures per-run metrics for each opportunity. Pipeline writes snapshots after Stage 3. Frontend replaces TrackingRadar with a rich card layout featuring SVG sparklines. Existing OpportunityDetail dialog gains a "Trend Dynamics" section.

**Tech Stack:** SQLAlchemy async (model + repo), Alembic migration, FastAPI endpoints, React + TypeScript + SVG charts, shadcn/ui components.

---

## Task 1: OpportunitySnapshot Model + Migration

**Files:**
- Create: `backend/src/app/models/opportunity_snapshot.py`
- Modify: `backend/src/app/models/__init__.py`
- Modify: `backend/alembic/env.py`

**Step 1: Create the model**

Create `backend/src/app/models/opportunity_snapshot.py`:

```python
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Date, Float, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class OpportunitySnapshot(Base):
    __tablename__ = "opportunity_snapshots"
    __table_args__ = (
        UniqueConstraint("opportunity_id", "run_id", name="uq_snapshot_opp_run"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pipeline_runs.id", ondelete="CASCADE"), nullable=False,
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    overall_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    post_count: Mapped[int] = mapped_column(Integer, default=0)
    total_upvotes: Mapped[int] = mapped_column(Integer, default=0)
    total_comments: Mapped[int] = mapped_column(Integer, default=0)
    platform_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
    )
```

**Step 2: Register model in `__init__.py`**

Add to `backend/src/app/models/__init__.py` imports:

```python
from app.models.opportunity_snapshot import OpportunitySnapshot
```

Add `"OpportunitySnapshot"` to the `__all__` list.

**Step 3: Register model in `alembic/env.py`**

Add after the other model imports (around line 26):

```python
from app.models.opportunity_snapshot import OpportunitySnapshot  # noqa: F401
```

**Step 4: Generate and apply migration**

Run:
```bash
cd backend && alembic revision --autogenerate -m "add opportunity_snapshots table"
```

Review the generated migration file, then:
```bash
cd backend && alembic upgrade head
```

**Step 5: Commit**

```bash
git add backend/src/app/models/opportunity_snapshot.py backend/src/app/models/__init__.py backend/alembic/env.py backend/alembic/versions/
git commit -m "feat: add OpportunitySnapshot model and migration"
```

---

## Task 2: OpportunitySnapshotRepo

**Files:**
- Create: `backend/src/app/repos/opportunity_snapshot_repo.py`
- Create: `backend/tests/repos/test_opportunity_snapshot_repo.py`

**Step 1: Write the repo test**

Create `backend/tests/repos/test_opportunity_snapshot_repo.py`:

```python
import uuid
from datetime import date, datetime, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity_snapshot import OpportunitySnapshot
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo


@pytest.mark.asyncio
async def test_bulk_create_and_list(db_session: AsyncSession, sample_opportunity):
    """Snapshots can be created in bulk and listed by opportunity."""
    repo = OpportunitySnapshotRepo(db_session)
    run_id = uuid.uuid4()
    snapshots = [
        OpportunitySnapshot(
            opportunity_id=sample_opportunity.id,
            run_id=run_id,
            snapshot_date=date(2026, 3, 1),
            overall_score=72.0,
            post_count=3,
            total_upvotes=120,
            total_comments=45,
            platform_count=2,
        )
    ]
    await repo.bulk_create(snapshots)

    result = await repo.list_by_opportunity(sample_opportunity.id, days=30)
    assert len(result) == 1
    assert result[0].overall_score == 72.0


@pytest.mark.asyncio
async def test_list_recent_for_opportunities(db_session: AsyncSession, sample_opportunity):
    """Bulk fetch recent snapshots for multiple opportunities."""
    repo = OpportunitySnapshotRepo(db_session)
    run_id = uuid.uuid4()
    snapshots = [
        OpportunitySnapshot(
            opportunity_id=sample_opportunity.id,
            run_id=run_id,
            snapshot_date=date(2026, 3, 5),
            overall_score=80.0,
            post_count=5,
        )
    ]
    await repo.bulk_create(snapshots)

    result = await repo.list_recent_for_opportunities(
        [sample_opportunity.id], limit_per_opp=7,
    )
    assert sample_opportunity.id in result
    assert len(result[sample_opportunity.id]) == 1
```

Note: `sample_opportunity` fixture needs to exist in `conftest.py`. If it doesn't, create a minimal one that inserts an Opportunity row with required fields. Check existing test fixtures first.

**Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/repos/test_opportunity_snapshot_repo.py -v
```

Expected: FAIL (module not found)

**Step 3: Write the repo**

Create `backend/src/app/repos/opportunity_snapshot_repo.py`:

```python
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity_snapshot import OpportunitySnapshot


class OpportunitySnapshotRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def bulk_create(self, snapshots: list[OpportunitySnapshot]) -> None:
        self.session.add_all(snapshots)
        await self.session.flush()

    async def list_by_opportunity(
        self, opportunity_id: uuid.UUID, days: int = 30,
    ) -> list[OpportunitySnapshot]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        stmt = (
            select(OpportunitySnapshot)
            .where(
                OpportunitySnapshot.opportunity_id == opportunity_id,
                OpportunitySnapshot.snapshot_date >= cutoff.date(),
            )
            .order_by(OpportunitySnapshot.snapshot_date.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_recent_for_opportunities(
        self,
        opportunity_ids: list[uuid.UUID],
        limit_per_opp: int = 7,
    ) -> dict[uuid.UUID, list[OpportunitySnapshot]]:
        """Fetch recent snapshots for multiple opportunities (for sparklines)."""
        if not opportunity_ids:
            return {}
        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        stmt = (
            select(OpportunitySnapshot)
            .where(
                OpportunitySnapshot.opportunity_id.in_(opportunity_ids),
                OpportunitySnapshot.snapshot_date >= cutoff.date(),
            )
            .order_by(
                OpportunitySnapshot.opportunity_id,
                OpportunitySnapshot.snapshot_date.asc(),
            )
        )
        result = await self.session.execute(stmt)
        grouped: dict[uuid.UUID, list[OpportunitySnapshot]] = defaultdict(list)
        for snap in result.scalars().all():
            if len(grouped[snap.opportunity_id]) < limit_per_opp:
                grouped[snap.opportunity_id].append(snap)
        return dict(grouped)
```

**Step 4: Run tests**

```bash
cd backend && python -m pytest tests/repos/test_opportunity_snapshot_repo.py -v
```

Expected: PASS (or fixture adjustments needed — fix as needed)

**Step 5: Commit**

```bash
git add backend/src/app/repos/opportunity_snapshot_repo.py backend/tests/repos/test_opportunity_snapshot_repo.py
git commit -m "feat: add OpportunitySnapshotRepo with bulk create and query methods"
```

---

## Task 3: Pipeline Snapshot Writing

**Files:**
- Modify: `backend/src/app/services/pipeline.py` (after line ~983 where opportunities are saved)
- Modify: `backend/src/app/services/pipeline_factory.py` (inject snapshot repo)

**Step 1: Add snapshot repo to pipeline constructor**

In `pipeline_factory.py`, find where `AnalysisPipeline` is instantiated. Add `opportunity_snapshot_repo` parameter. Pass `OpportunitySnapshotRepo(session)`.

In `pipeline.py` `__init__`, add `self.snapshot_repo = opportunity_snapshot_repo` parameter (with `None` default for backward compat).

**Step 2: Write snapshots after Stage 3 saves opportunities**

In `pipeline.py`, after line ~983 (`saved_opportunities = await self.opportunity_repo.create_many(...)`), add:

```python
# Write trend snapshots
if self.snapshot_repo and saved_opportunities:
    from app.models.opportunity_snapshot import OpportunitySnapshot
    snapshots = []
    for saved in saved_opportunities:
        data_sig = saved.data_signals or {}
        snapshots.append(OpportunitySnapshot(
            opportunity_id=saved.id,
            run_id=run_id,
            snapshot_date=datetime.now(timezone.utc).date(),
            overall_score=saved.overall_score,
            post_count=data_sig.get("post_count", 0),
            total_upvotes=data_sig.get("total_upvotes", 0),
            total_comments=data_sig.get("total_comments", 0),
            platform_count=data_sig.get("platform_count", 0),
        ))
    try:
        await self.snapshot_repo.bulk_create(snapshots)
        logger.info(f"Wrote {len(snapshots)} trend snapshots for user {user_id}")
    except Exception:
        logger.warning(f"Failed to write trend snapshots for user {user_id}", exc_info=True)
```

Also write snapshots for historically matched opportunities (those updated via `update_occurrence`). In the occurrence tracking loop (around line 927-944), collect matched opportunity IDs and their data. After the loop, write snapshots for those too:

```python
# After the main opportunity save loop, also snapshot historically matched opps
if self.snapshot_repo and historical_matches:
    historical_snapshots = []
    for idx_str, match in historical_matches.items():
        idx = int(idx_str)
        if idx < len(shared_result.clusters):
            cluster = shared_result.clusters[idx]
            data_sig = cluster_data_signals.get(idx) or self._compute_data_signals(cluster)
            historical_snapshots.append(OpportunitySnapshot(
                opportunity_id=uuid.UUID(match["id"]),
                run_id=run_id,
                snapshot_date=datetime.now(timezone.utc).date(),
                overall_score=None,  # score belongs to new opp, not historical
                post_count=data_sig.get("post_count", 0),
                total_upvotes=data_sig.get("total_upvotes", 0),
                total_comments=data_sig.get("total_comments", 0),
                platform_count=data_sig.get("platform_count", 0),
            ))
    if historical_snapshots:
        try:
            await self.snapshot_repo.bulk_create(historical_snapshots)
        except Exception:
            logger.warning("Failed to write historical snapshots", exc_info=True)
```

**Step 3: Test manually or run existing pipeline tests**

```bash
cd backend && python -m pytest tests/ -k "pipeline" -v
```

Expected: Existing tests pass (snapshot_repo defaults to None, no snapshots written).

**Step 4: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/src/app/services/pipeline_factory.py
git commit -m "feat: write opportunity trend snapshots after Stage 3"
```

---

## Task 4: Backend APIs (trend + source-posts)

**Files:**
- Modify: `backend/src/app/api/deps.py`
- Modify: `backend/src/app/api/v1/opportunities.py`
- Modify: `backend/src/app/repos/raw_post_repo.py`
- Modify: `backend/src/app/repos/opportunity_repo.py` (extend list_starred)

**Step 1: Add dependency injection for new repos**

In `backend/src/app/api/deps.py`, add:

```python
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo

async def get_opportunity_snapshot_repo(db: AsyncSession = Depends(get_db)) -> OpportunitySnapshotRepo:
    return OpportunitySnapshotRepo(db)
```

**Step 2: Add `get_by_source_ids` to RawPostRepo**

In `backend/src/app/repos/raw_post_repo.py`, add method:

```python
async def get_by_source_ids(self, source_ids: list[str], limit: int = 10) -> list[RawPost]:
    """Get raw posts by their source_id values."""
    if not source_ids:
        return []
    stmt = (
        select(RawPost)
        .where(RawPost.source_id.in_(source_ids))
        .order_by(RawPost.posted_at.desc().nullslast())
        .limit(limit)
    )
    result = await self.session.execute(stmt)
    return list(result.scalars().all())
```

**Step 3: Extend starred API to inline snapshots**

In `backend/src/app/api/v1/opportunities.py`, modify the `GET /opportunities/starred` endpoint (lines 110-119):

```python
@router.get("/opportunities/starred")
async def list_starred(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
    snapshot_repo: OpportunitySnapshotRepo = Depends(get_opportunity_snapshot_repo),
    limit: int = 50,
    offset: int = 0,
):
    opportunities = await repo.list_starred(user_id, limit=limit, offset=offset)
    if not opportunities:
        return []

    # Inline recent snapshots for sparklines
    opp_ids = [o.id for o in opportunities]
    snapshots_map = await snapshot_repo.list_recent_for_opportunities(opp_ids, limit_per_opp=7)

    result = []
    for opp in opportunities:
        opp_dict = _opportunity_to_dict(opp)  # use existing serialization helper
        snaps = snapshots_map.get(opp.id, [])
        opp_dict["recent_snapshots"] = [
            {
                "date": str(s.snapshot_date),
                "score": s.overall_score,
                "post_count": s.post_count,
                "upvotes": s.total_upvotes,
                "comments": s.total_comments,
                "platforms": s.platform_count,
            }
            for s in snaps
        ]
        result.append(opp_dict)
    return result
```

Note: Check how existing endpoints serialize Opportunity objects. If they return ORM objects directly (relying on Pydantic), you may need to adjust. Look at the existing `list_starred` implementation and follow the same pattern, just adding the `recent_snapshots` field.

**Step 4: Add trend endpoint**

In `backend/src/app/api/v1/opportunities.py`, add:

```python
@router.get("/opportunities/{opportunity_id}/trend")
async def get_opportunity_trend(
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    snapshot_repo: OpportunitySnapshotRepo = Depends(get_opportunity_snapshot_repo),
    days: int = 30,
):
    snapshots = await snapshot_repo.list_by_opportunity(opportunity_id, days=days)
    return [
        {
            "date": str(s.snapshot_date),
            "score": s.overall_score,
            "post_count": s.post_count,
            "upvotes": s.total_upvotes,
            "comments": s.total_comments,
            "platforms": s.platform_count,
        }
        for s in snapshots
    ]
```

**Step 5: Add source-posts endpoint**

In `backend/src/app/api/v1/opportunities.py`, add:

```python
@router.get("/opportunities/{opportunity_id}/source-posts")
async def get_opportunity_source_posts(
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
    raw_post_repo: RawPostRepo = Depends(get_raw_post_repo),
    limit: int = 10,
):
    opp = await repo.get_by_id(opportunity_id)
    if not opp or opp.user_id != user_id:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    source_ids = opp.source_posts or []
    if not source_ids:
        return []

    posts = await raw_post_repo.get_by_source_ids(source_ids, limit=limit)
    return [
        {
            "source_id": p.source_id,
            "title": p.title,
            "source": p.source,
            "community": p.community,
            "score": p.score,
            "num_comments": p.num_comments,
            "posted_at": p.posted_at.isoformat() if p.posted_at else None,
        }
        for p in posts
    ]
```

Make sure to add `get_raw_post_repo` to `deps.py` if it doesn't exist.

**Step 6: Run tests**

```bash
cd backend && python -m pytest tests/api/ -v
```

**Step 7: Commit**

```bash
git add backend/src/app/api/deps.py backend/src/app/api/v1/opportunities.py backend/src/app/repos/raw_post_repo.py
git commit -m "feat: add trend snapshot and source-posts APIs for My Opportunities"
```

---

## Task 5: Frontend API Types + Endpoints

**Files:**
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/api/endpoints.ts`

**Step 1: Add types**

In `frontend/src/api/types.ts`, add after the Opportunity interface:

```typescript
export interface OpportunitySnapshot {
  date: string;
  score: number | null;
  post_count: number;
  upvotes?: number;
  comments?: number;
  platforms?: number;
}

export interface OpportunityWithSnapshots extends Opportunity {
  recent_snapshots: OpportunitySnapshot[];
}

export interface SourcePost {
  source_id: string;
  title: string;
  source: string;
  community: string;
  score: number;
  num_comments: number;
  posted_at: string | null;
}
```

**Step 2: Update endpoints**

In `frontend/src/api/endpoints.ts`, update `trackingApi`:

```typescript
export const trackingApi = {
  signals: (limit = 50, offset = 0) =>
    api.get<OpportunityWithSnapshots[]>("/opportunities/starred", { params: { limit, offset } }),
};
```

Add to `opportunityApi`:

```typescript
  getTrend: (id: string, days = 30) =>
    api.get<OpportunitySnapshot[]>(`/opportunities/${id}/trend`, { params: { days } }),
  getSourcePosts: (id: string, limit = 10) =>
    api.get<SourcePost[]>(`/opportunities/${id}/source-posts`, { params: { limit } }),
```

Add the imports for the new types at the top of `endpoints.ts`.

**Step 3: Commit**

```bash
git add frontend/src/api/types.ts frontend/src/api/endpoints.ts
git commit -m "feat: add trend snapshot and source-posts API types and endpoints"
```

---

## Task 6: MiniSparkline + TrendChart Components

**Files:**
- Create: `frontend/src/components/tracking/MiniSparkline.tsx`
- Create: `frontend/src/components/tracking/TrendChart.tsx`

**Step 1: Create MiniSparkline**

Create `frontend/src/components/tracking/MiniSparkline.tsx`:

```typescript
import type { OpportunitySnapshot } from "@/api/types"

interface MiniSparklineProps {
  snapshots: OpportunitySnapshot[]
  width?: number
  height?: number
}

export default function MiniSparkline({ snapshots, width = 120, height = 40 }: MiniSparklineProps) {
  if (snapshots.length < 2) {
    return <div style={{ width, height }} className="flex items-center justify-center text-xs text-muted-foreground">--</div>
  }

  const scores = snapshots.map(s => s.score ?? 0)
  const min = Math.min(...scores)
  const max = Math.max(...scores)
  const range = max - min || 1

  const padding = 4
  const chartW = width - padding * 2
  const chartH = height - padding * 2

  const points = scores.map((score, i) => {
    const x = padding + (i / (scores.length - 1)) * chartW
    const y = padding + chartH - ((score - min) / range) * chartH
    return `${x},${y}`
  })

  const polyline = points.join(" ")
  const areaPoints = `${padding},${height - padding} ${polyline} ${width - padding},${height - padding}`

  return (
    <svg width={width} height={height} className="shrink-0">
      <defs>
        <linearGradient id="sparkFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="rgb(59, 130, 246)" stopOpacity="0.3" />
          <stop offset="100%" stopColor="rgb(59, 130, 246)" stopOpacity="0.0" />
        </linearGradient>
      </defs>
      <polygon points={areaPoints} fill="url(#sparkFill)" />
      <polyline points={polyline} fill="none" stroke="rgb(59, 130, 246)" strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  )
}
```

**Step 2: Create TrendChart**

Create `frontend/src/components/tracking/TrendChart.tsx`:

```typescript
import { useState } from "react"
import type { OpportunitySnapshot } from "@/api/types"

interface TrendChartProps {
  snapshots: OpportunitySnapshot[]
  height?: number
}

export default function TrendChart({ snapshots, height = 100 }: TrendChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null)

  if (snapshots.length < 2) {
    return (
      <div style={{ height }} className="flex items-center justify-center text-sm text-muted-foreground">
        Not enough data to show trend
      </div>
    )
  }

  const scores = snapshots.map(s => s.score ?? 0)
  const min = Math.min(...scores) - 5
  const max = Math.max(...scores) + 5
  const range = max - min || 1

  const width = 600
  const padX = 40
  const padY = 12
  const chartW = width - padX * 2
  const chartH = height - padY * 2

  const points = scores.map((score, i) => ({
    x: padX + (i / (scores.length - 1)) * chartW,
    y: padY + chartH - ((score - min) / range) * chartH,
    score,
    date: snapshots[i].date,
  }))

  const polyline = points.map(p => `${p.x},${p.y}`).join(" ")
  const areaPoints = `${padX},${padY + chartH} ${polyline} ${padX + chartW},${padY + chartH}`

  // Show ~5 date labels evenly spaced
  const labelCount = Math.min(5, snapshots.length)
  const labelIndices = Array.from({ length: labelCount }, (_, i) =>
    Math.round((i / (labelCount - 1)) * (snapshots.length - 1))
  )

  return (
    <div className="relative w-full">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full" style={{ height }}>
        <defs>
          <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="rgb(59, 130, 246)" stopOpacity="0.25" />
            <stop offset="100%" stopColor="rgb(59, 130, 246)" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        <polygon points={areaPoints} fill="url(#trendFill)" />
        <polyline points={polyline} fill="none" stroke="rgb(59, 130, 246)" strokeWidth="2" strokeLinejoin="round" />
        {points.map((p, i) => (
          <circle
            key={i}
            cx={p.x}
            cy={p.y}
            r={hoverIdx === i ? 4 : 2.5}
            fill={hoverIdx === i ? "rgb(59, 130, 246)" : "rgb(30, 64, 175)"}
            stroke="rgb(59, 130, 246)"
            strokeWidth="1"
            className="cursor-pointer"
            onMouseEnter={() => setHoverIdx(i)}
            onMouseLeave={() => setHoverIdx(null)}
          />
        ))}
        {/* Date labels */}
        {labelIndices.map(idx => (
          <text
            key={idx}
            x={points[idx].x}
            y={height - 1}
            textAnchor="middle"
            className="fill-muted-foreground"
            fontSize="10"
          >
            {snapshots[idx].date.slice(5)}
          </text>
        ))}
      </svg>
      {/* Tooltip */}
      {hoverIdx !== null && (
        <div
          className="absolute -top-8 px-2 py-1 rounded bg-popover border border-border text-xs shadow-md pointer-events-none"
          style={{ left: `${(points[hoverIdx].x / width) * 100}%`, transform: "translateX(-50%)" }}
        >
          {points[hoverIdx].date}: {points[hoverIdx].score}
        </div>
      )}
    </div>
  )
}
```

**Step 3: Commit**

```bash
git add frontend/src/components/tracking/MiniSparkline.tsx frontend/src/components/tracking/TrendChart.tsx
git commit -m "feat: add MiniSparkline and TrendChart SVG components"
```

---

## Task 7: RecentSignals Component

**Files:**
- Create: `frontend/src/components/tracking/RecentSignals.tsx`

**Step 1: Create the component**

Create `frontend/src/components/tracking/RecentSignals.tsx`:

```typescript
import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import type { SourcePost } from "@/api/types"
import { opportunityApi } from "@/api/endpoints"
import { ExternalLink } from "lucide-react"

interface RecentSignalsProps {
  opportunityId: string
}

function timeAgo(dateStr: string | null, t: (key: string, opts?: Record<string, unknown>) => string): string {
  if (!dateStr) return ""
  const days = Math.floor((Date.now() - new Date(dateStr).getTime()) / (1000 * 60 * 60 * 24))
  if (days === 0) return t("trend.today", "today")
  return t("trend.daysAgo", { count: days, defaultValue: `${days}d ago` })
}

export default function RecentSignals({ opportunityId }: RecentSignalsProps) {
  const { t } = useTranslation()
  const [posts, setPosts] = useState<SourcePost[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    opportunityApi
      .getSourcePosts(opportunityId, 5)
      .then(res => setPosts(res.data))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [opportunityId])

  if (loading) {
    return <div className="text-xs text-muted-foreground py-2">{t("common.loading", "Loading...")}</div>
  }

  if (posts.length === 0) {
    return <div className="text-xs text-muted-foreground py-2">{t("trend.noSignals", "No source posts available")}</div>
  }

  return (
    <div className="space-y-2">
      <h4 className="text-xs font-medium text-muted-foreground">{t("trend.recentSignals")}</h4>
      {posts.map(post => (
        <div key={post.source_id} className="flex items-start gap-2 text-xs">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-1.5 text-muted-foreground">
              <span className="font-medium">{post.community || post.source}</span>
              <span>·</span>
              <span>{timeAgo(post.posted_at, t)}</span>
            </div>
            <p className="text-foreground/80 truncate">{post.title}</p>
            <div className="flex items-center gap-2 text-muted-foreground mt-0.5">
              {post.score > 0 && <span>{post.score} upvotes</span>}
              {post.num_comments > 0 && <span>{post.num_comments} comments</span>}
            </div>
          </div>
          <ExternalLink className="h-3 w-3 text-muted-foreground shrink-0 mt-1" />
        </div>
      ))}
    </div>
  )
}
```

**Step 2: Commit**

```bash
git add frontend/src/components/tracking/RecentSignals.tsx
git commit -m "feat: add RecentSignals component for source post display"
```

---

## Task 8: OpportunityWatchCard Component

**Files:**
- Create: `frontend/src/components/tracking/OpportunityWatchCard.tsx`

**Step 1: Create the card component**

Create `frontend/src/components/tracking/OpportunityWatchCard.tsx`:

```typescript
import { useTranslation } from "react-i18next"
import type { OpportunityWithSnapshots } from "@/api/types"
import MiniSparkline from "./MiniSparkline"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import { Star } from "lucide-react"

interface OpportunityWatchCardProps {
  opportunity: OpportunityWithSnapshots
  onClick: () => void
}

const trendColors: Record<string, string> = {
  rising: "border-l-orange-500",
  stable: "border-l-muted-foreground/40",
  declining: "border-l-emerald-500",
  new: "border-l-blue-500",
}

const trendLabels: Record<string, { icon: string; key: string }> = {
  rising: { icon: "\u2197\uFE0F", key: "rising" },
  stable: { icon: "\u27A1\uFE0F", key: "stable" },
  declining: { icon: "\u2198\uFE0F", key: "declining" },
  new: { icon: "\u2728", key: "new" },
}

function isNew(lastSeenAt: string | null): boolean {
  if (!lastSeenAt) return false
  const daysSince = (Date.now() - new Date(lastSeenAt).getTime()) / (1000 * 60 * 60 * 24)
  return daysSince <= 3
}

export default function OpportunityWatchCard({ opportunity: opp, onClick }: OpportunityWatchCardProps) {
  const { t } = useTranslation()
  const trend = opp.trend_direction || "new"
  const trendInfo = trendLabels[trend] || trendLabels.new
  const showNew = isNew(opp.last_seen_at)

  const firstSeenDays = opp.first_seen_at
    ? Math.floor((Date.now() - new Date(opp.first_seen_at).getTime()) / (1000 * 60 * 60 * 24))
    : null

  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "w-full text-left rounded-2xl border border-border bg-card p-4 border-l-4 transition-colors hover:bg-accent/50",
        trendColors[trend] || trendColors.new,
      )}
    >
      {/* Top row: title + score */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <Star className="h-3.5 w-3.5 fill-amber-500 text-amber-500 shrink-0" />
            <h3 className="text-sm font-semibold text-foreground truncate">{opp.title}</h3>
          </div>
          <p className="text-xs text-muted-foreground line-clamp-1 mt-1">{opp.one_liner}</p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <span className="text-xs">{trendInfo.icon} {t(`myOpportunities.filter.${trendInfo.key}`)}</span>
          <div className={cn(
            "flex items-center justify-center w-10 h-10 rounded-xl",
            (opp.overall_score ?? 0) >= 70 ? "bg-green-500/10" :
            (opp.overall_score ?? 0) >= 40 ? "bg-amber-500/10" : "bg-destructive/10",
          )}>
            <span className={cn(
              "text-sm font-bold tabular-nums",
              (opp.overall_score ?? 0) >= 70 ? "text-green-500" :
              (opp.overall_score ?? 0) >= 40 ? "text-amber-500" : "text-destructive",
            )}>
              {opp.overall_score ?? 0}
            </span>
          </div>
        </div>
      </div>

      {/* Sparkline + stats */}
      <div className="flex items-center justify-between mt-3">
        <MiniSparkline snapshots={opp.recent_snapshots || []} />
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <span>{t("tracking.occurrences")}: {opp.occurrence_count}</span>
          <span>·</span>
          <span>{opp.cross_platform_count} {t("card.platforms")}</span>
          {firstSeenDays !== null && (
            <>
              <span>·</span>
              <span>{t("tracking.firstSeen")} {firstSeenDays}d</span>
            </>
          )}
          {showNew && (
            <Badge variant="default" className="text-[10px] px-1.5 py-0 h-4 ml-1">
              {t("myOpportunities.new")}
            </Badge>
          )}
        </div>
      </div>
    </button>
  )
}
```

**Step 2: Commit**

```bash
git add frontend/src/components/tracking/OpportunityWatchCard.tsx
git commit -m "feat: add OpportunityWatchCard with sparkline and trend indicators"
```

---

## Task 9: MyOpportunities Page

**Files:**
- Create: `frontend/src/pages/MyOpportunities.tsx`
- Delete: `frontend/src/pages/TrackingRadar.tsx` (after wiring)

**Step 1: Create the page**

Create `frontend/src/pages/MyOpportunities.tsx`:

```typescript
import { useEffect, useState, useMemo } from "react"
import { useTranslation } from "react-i18next"
import type { OpportunityWithSnapshots } from "@/api/types"
import { trackingApi, opportunityApi } from "@/api/endpoints"
import OpportunityWatchCard from "@/components/tracking/OpportunityWatchCard"
import OpportunityDetail from "@/components/opportunity-detail"
import { Radar } from "lucide-react"
import { Skeleton } from "@/components/ui/skeleton"
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog"
import { cn } from "@/lib/utils"

type TrendFilter = "all" | "rising" | "stable" | "declining"

const FILTERS: TrendFilter[] = ["all", "rising", "stable", "declining"]

export default function MyOpportunities() {
  const { t } = useTranslation()
  const [opportunities, setOpportunities] = useState<OpportunityWithSnapshots[]>([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState<TrendFilter>("all")
  const [selectedId, setSelectedId] = useState<string | null>(null)

  useEffect(() => {
    trackingApi
      .signals(100)
      .then(res => setOpportunities(res.data))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const filtered = useMemo(() => {
    if (filter === "all") return opportunities
    return opportunities.filter(o => o.trend_direction === filter)
  }, [opportunities, filter])

  const risingCount = opportunities.filter(o => o.trend_direction === "rising").length
  const newSignalCount = opportunities.filter(o => {
    if (!o.last_seen_at) return false
    return (Date.now() - new Date(o.last_seen_at).getTime()) / (1000 * 60 * 60 * 24) <= 3
  }).length

  const selectedOpp = useMemo(
    () => opportunities.find(o => o.id === selectedId) ?? null,
    [opportunities, selectedId],
  )

  function handleStatusUpdate(id: string, status: string, reason?: string) {
    opportunityApi.updateStatus(id, status, reason).catch(() => {})
    if (status !== "starred") {
      setOpportunities(prev => prev.filter(o => o.id !== id))
      setSelectedId(null)
    }
  }

  if (loading) {
    return (
      <div className="space-y-4 p-6">
        <Skeleton className="h-8 w-80 rounded-xl" />
        <div className="space-y-3">
          {[1, 2, 3].map(i => <Skeleton key={i} className="h-32 rounded-2xl" />)}
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-5 p-6">
      {/* Summary line + filters */}
      <div>
        <h1 className="text-xl font-bold text-foreground">{t("myOpportunities.title")}</h1>
        {opportunities.length > 0 && (
          <p className="text-sm text-muted-foreground mt-1">
            {t("myOpportunities.summary", {
              total: opportunities.length,
              rising: risingCount,
              new: newSignalCount,
            })}
          </p>
        )}
        {opportunities.length > 0 && (
          <div className="flex items-center gap-2 mt-3">
            {FILTERS.map(f => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                className={cn(
                  "px-3 py-1 rounded-full text-xs font-medium transition-colors",
                  filter === f
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted text-muted-foreground hover:bg-accent",
                )}
              >
                {t(`myOpportunities.filter.${f}`)}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Cards */}
      {filtered.length > 0 ? (
        <div className="space-y-3">
          {filtered.map(opp => (
            <OpportunityWatchCard
              key={opp.id}
              opportunity={opp}
              onClick={() => setSelectedId(opp.id)}
            />
          ))}
        </div>
      ) : opportunities.length > 0 ? (
        <div className="text-center py-12 text-sm text-muted-foreground">
          {t("myOpportunities.noFilterResults", "No opportunities match this filter")}
        </div>
      ) : (
        <div className="text-center py-16">
          <Radar className="mx-auto h-16 w-16 text-muted-foreground/50 mb-4" />
          <h3 className="text-lg font-semibold text-foreground mb-1">{t("myOpportunities.empty.title")}</h3>
          <p className="text-sm text-muted-foreground max-w-sm mx-auto">{t("myOpportunities.empty.description")}</p>
        </div>
      )}

      {/* Detail dialog */}
      <Dialog open={!!selectedOpp} onOpenChange={() => setSelectedId(null)}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto p-0">
          <DialogTitle className="sr-only">{selectedOpp?.title}</DialogTitle>
          <DialogDescription className="sr-only">Opportunity details</DialogDescription>
          {selectedOpp && (
            <OpportunityDetail
              opportunity={selectedOpp}
              onStatusUpdate={handleStatusUpdate}
              onClose={() => setSelectedId(null)}
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  )
}
```

**Step 2: Commit**

```bash
git add frontend/src/pages/MyOpportunities.tsx
git commit -m "feat: add MyOpportunities page with watchlist layout and filtering"
```

---

## Task 10: Extend OpportunityDetail with Trend Dynamics Section

**Files:**
- Modify: `frontend/src/components/opportunity-detail.tsx`

**Step 1: Add trend section to the dialog**

In `opportunity-detail.tsx`, add imports at top:

```typescript
import TrendChart from "@/components/tracking/TrendChart"
import RecentSignals from "@/components/tracking/RecentSignals"
import type { OpportunitySnapshot } from "@/api/types"
import { opportunityApi } from "@/api/endpoints"  // may already be imported
```

Add state for trend data inside the component:

```typescript
const [trendData, setTrendData] = useState<OpportunitySnapshot[]>([])

useEffect(() => {
  opportunityApi.getTrend(opp.id).then(res => setTrendData(res.data)).catch(() => {})
}, [opp.id])
```

Before the Separator that precedes the Action Buttons section (around line 643-647), insert:

```tsx
{/* Trend Dynamics */}
{(opp.occurrence_count > 1 || trendData.length > 0) && (
  <>
    <Separator />
    <div className="space-y-3">
      <SectionTitle label={t("trend.title", "Trend Dynamics")} />
      {trendData.length >= 2 && <TrendChart snapshots={trendData} />}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {opp.trend_direction && (
          <Badge variant="outline" className="rounded-full">
            {t(`myOpportunities.filter.${opp.trend_direction}`, opp.trend_direction)}
          </Badge>
        )}
        <Badge variant="outline" className="rounded-full">
          {t("tracking.occurrences")}: {opp.occurrence_count}
        </Badge>
        {opp.first_seen_at && (
          <Badge variant="outline" className="rounded-full">
            {t("tracking.firstSeen")}: {new Date(opp.first_seen_at).toLocaleDateString()}
          </Badge>
        )}
        {opp.cross_platform_count > 1 && (
          <Badge variant="outline" className="rounded-full">
            {opp.cross_platform_count} {t("card.platforms")}
          </Badge>
        )}
      </div>
      <RecentSignals opportunityId={opp.id} />
    </div>
  </>
)}
```

**Step 2: Commit**

```bash
git add frontend/src/components/opportunity-detail.tsx
git commit -m "feat: add Trend Dynamics section to OpportunityDetail dialog"
```

---

## Task 11: Routing, Sidebar, i18n

**Files:**
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/components/app-sidebar.tsx`
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`
- Delete: `frontend/src/pages/TrackingRadar.tsx`
- Delete: `frontend/src/components/tracking/SignalCard.tsx`

**Step 1: Update routing in App.tsx**

- Replace `const TrackingRadar = lazy(...)` with `const MyOpportunities = lazy(() => import("./pages/MyOpportunities"))`
- Change the `/tracking` route to use `<MyOpportunities />`
- Add redirect: `<Route path="/tracking" element={<Navigate to="/my-opportunities" replace />} />`
- Add new route for `/my-opportunities` using `<MyOpportunities />`

**Step 2: Update sidebar**

In `app-sidebar.tsx` line 45, change:

```typescript
{ path: "/my-opportunities", labelKey: "nav.myOpportunities", icon: Radar },
```

**Step 3: Update i18n**

In `en.ts`, replace the `tracking` section and add `myOpportunities` + `trend`:

```typescript
    myOpportunities: {
      title: "My Opportunities",
      summary: "Tracking {{total}} opportunities \u00B7 {{rising}} rising \u00B7 {{new}} new signals",
      filter: {
        all: "All",
        rising: "Rising",
        stable: "Stable",
        declining: "Declining",
        new: "New",
      },
      new: "NEW",
      noFilterResults: "No opportunities match this filter",
      empty: {
        title: "No tracked opportunities yet",
        description: "Star opportunities in your daily briefing to track them here.",
      },
    },
    trend: {
      title: "Trend Dynamics",
      recentSignals: "Recent Signals",
      noSignals: "No source posts available",
      today: "today",
      daysAgo: "{{count}}d ago",
    },
```

In `zh.ts`, add the equivalent:

```typescript
    myOpportunities: {
      title: "\u6211\u7684\u673A\u4F1A",
      summary: "\u8FFD\u8E2A {{total}} \u4E2A\u673A\u4F1A \u00B7 {{rising}} \u4E2A\u5347\u6E29 \u00B7 {{new}} \u4E2A\u65B0\u4FE1\u53F7",
      filter: {
        all: "\u5168\u90E8",
        rising: "\u5347\u6E29",
        stable: "\u7A33\u5B9A",
        declining: "\u8870\u9000",
        new: "\u65B0\u53D1\u73B0",
      },
      new: "NEW",
      noFilterResults: "\u6CA1\u6709\u7B26\u5408\u7B5B\u9009\u7684\u673A\u4F1A",
      empty: {
        title: "\u8FD8\u6CA1\u6709\u8FFD\u8E2A\u7684\u673A\u4F1A",
        description: "\u5728\u6BCF\u65E5\u7B80\u62A5\u4E2D\u6807\u8BB0\u611F\u5174\u8DA3\u7684\u673A\u4F1A\uFF0C\u5B83\u4EEC\u4F1A\u51FA\u73B0\u5728\u8FD9\u91CC\u3002",
      },
    },
    trend: {
      title: "\u8D8B\u52BF\u52A8\u6001",
      recentSignals: "\u6700\u8FD1\u4FE1\u53F7",
      noSignals: "\u6682\u65E0\u6765\u6E90\u5E16\u5B50",
      today: "\u4ECA\u5929",
      daysAgo: "{{count}}\u5929\u524D",
    },
```

Also update `nav.trackingRadar` to `nav.myOpportunities` in both files.

Keep old `tracking` i18n keys that are still used elsewhere (like in SignalCard being removed — check if any other component uses them. If not, remove them).

**Step 4: Delete old files**

```bash
rm frontend/src/pages/TrackingRadar.tsx
rm frontend/src/components/tracking/SignalCard.tsx
```

**Step 5: Verify build**

```bash
cd frontend && npm run build
```

Expected: Build succeeds with no errors.

**Step 6: Commit**

```bash
git add -A frontend/src/
git commit -m "feat: replace Tracking Radar with My Opportunities page

- Update sidebar nav and routing (/my-opportunities)
- Add redirect from /tracking
- Update i18n keys (en + zh)
- Delete TrackingRadar.tsx and SignalCard.tsx"
```

---

## Task 12: Update Explore Page References

**Files:**
- Modify: `frontend/src/pages/Explore.tsx`
- Modify: `frontend/src/components/command-palette.tsx`

**Step 1: Update Explore page**

The Explore page currently imports `trackingApi` and loads starred items. Since the starred API response type changed to `OpportunityWithSnapshots`, update the type used in Explore. The page should still work since `OpportunityWithSnapshots` extends `Opportunity`.

Check `command-palette.tsx` for any `/tracking` references and update to `/my-opportunities`.

**Step 2: Verify**

```bash
cd frontend && npm run build
```

**Step 3: Commit**

```bash
git add frontend/src/pages/Explore.tsx frontend/src/components/command-palette.tsx
git commit -m "fix: update Explore and command palette for new tracking route"
```

---

## Task 13: Final Verification

**Step 1: Run backend tests**

```bash
cd backend && python -m pytest tests/ -v
```

**Step 2: Run frontend build**

```bash
cd frontend && npm run build
```

**Step 3: Manual smoke test**

Start the dev servers and verify:
1. Sidebar shows "My Opportunities" (not "Tracking Radar")
2. `/tracking` redirects to `/my-opportunities`
3. Starred opportunities appear with sparklines (after at least 2 pipeline runs)
4. Filter chips work (All/Rising/Stable/Declining)
5. Click card opens detail dialog with Trend Dynamics section
6. Recent Signals shows source posts
7. Empty state renders correctly when no starred opportunities
8. Explore page still works independently

**Step 4: Final commit if needed**

```bash
git commit -m "chore: final adjustments for My Opportunities feature"
```
