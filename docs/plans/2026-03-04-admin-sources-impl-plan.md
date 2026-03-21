# Admin Sources Management Page — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a standalone `/admin/sources` page to manage data source configs, monitor collection status, and run test collections.

**Architecture:** New backend admin router with 3 endpoints (list, update, test). 5 new fields on Source model for last-run tracking. Pipeline updated to record per-source stats after collection. Frontend page with left-right split layout (platform list + source cards with inline editing and test).

**Tech Stack:** FastAPI + SQLAlchemy (backend), React + shadcn/ui (frontend), Alembic migration for schema changes.

---

### Task 1: Add last_run fields to Source model + migration

**Files:**
- Modify: `backend/src/app/models/source.py`
- Create: `backend/alembic/versions/<auto>_add_source_last_run_fields.py` (via autogenerate)

**Step 1: Add fields to Source model**

In `backend/src/app/models/source.py`, add after the `created_at` field:

```python
from sqlalchemy import Text

# After existing created_at field:
last_run_at: Mapped[datetime | None] = mapped_column(
    TIMESTAMP(timezone=True), nullable=True
)
last_run_post_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
last_run_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
last_run_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
last_run_error: Mapped[str | None] = mapped_column(Text, nullable=True)
```

**Step 2: Generate and apply migration**

```bash
cd /Users/songping/AI/project/opportunity-radar/backend
alembic revision --autogenerate -m "add source last_run fields"
alembic upgrade head
```

**Step 3: Verify migration**

```bash
cd /Users/songping/AI/project/opportunity-radar/backend
python -c "
import asyncio
from app.models.database import engine
from sqlalchemy import inspect

async def check():
    async with engine.connect() as conn:
        columns = await conn.run_sync(lambda c: [col['name'] for col in inspect(c).get_columns('sources')])
        assert 'last_run_at' in columns, 'last_run_at missing'
        assert 'last_run_status' in columns, 'last_run_status missing'
        print('OK: all last_run fields present')

asyncio.run(check())
"
```

**Step 4: Commit**

```bash
git add backend/src/app/models/source.py backend/alembic/versions/
git commit -m "feat: add last_run tracking fields to Source model"
```

---

### Task 2: Add update_last_run to SourceRepo + track in pipeline

**Files:**
- Modify: `backend/src/app/repos/source_repo.py`
- Modify: `backend/src/app/services/pipeline.py`
- Test: `backend/tests/repos/test_source_repo.py` (if exists, else skip)

**Step 1: Add update_last_run method to SourceRepo**

In `backend/src/app/repos/source_repo.py`, add method:

```python
async def update_last_run(
    self,
    source_id: uuid.UUID,
    status: str,
    post_count: int = 0,
    duration_ms: int = 0,
    error: str | None = None,
) -> None:
    """Update last-run stats for a source."""
    from datetime import datetime, timezone
    stmt = select(Source).where(Source.id == source_id)
    result = await self.session.execute(stmt)
    source = result.scalar_one_or_none()
    if source:
        source.last_run_at = datetime.now(timezone.utc)
        source.last_run_post_count = post_count
        source.last_run_duration_ms = duration_ms
        source.last_run_status = status
        source.last_run_error = error
        await self.session.commit()
```

**Step 2: Track per-source stats in pipeline**

In `backend/src/app/services/pipeline.py`, modify `_collect_one` (around line 111) to track timing and update last_run:

```python
async def _collect_one(idx: int, source):
    nonlocal completed_count
    platform = source.platform
    label = f"{platform}/{source.identifier}"
    collector = self.collectors.get(platform)
    if not collector:
        logger.warning(
            f"No collector for platform '{platform}', skipping {source.name}"
        )
        completed_count += 1
        collect_items[idx] = {"status": "done", "label": label, "meta": "no collector"}
        await _progress("collecting", label, completed_count, total_sources, items=collect_items)
        return None, platform

    config = {
        "identifier": source.identifier,
        "hot_limit": (source.config or {}).get("hot_limit", 50),
        "new_limit": (source.config or {}).get("new_limit", 30),
    }
    if source.config:
        for key, value in source.config.items():
            if key not in config:
                config[key] = value

    import time as _time
    t0 = _time.monotonic()
    try:
        posts = await collector.collect(config)
        elapsed_ms = int((_time.monotonic() - t0) * 1000)
        completed_count += 1
        collect_items[idx] = {"status": "done", "label": label, "meta": f"{len(posts)} posts"}
        await _progress("collecting", label, completed_count, total_sources, items=collect_items)
        logger.info(
            f"Collected {len(posts)} posts from {platform}/{source.identifier}"
        )
        # Track last_run
        await self.source_repo.update_last_run(
            source.id, status="success", post_count=len(posts), duration_ms=elapsed_ms,
        )
        return posts, platform
    except Exception as e:
        elapsed_ms = int((_time.monotonic() - t0) * 1000)
        completed_count += 1
        collect_items[idx] = {"status": "done", "label": label, "meta": "failed"}
        await _progress("collecting", f"{label} (failed)", completed_count, total_sources, items=collect_items)
        logger.error(
            f"Failed to collect from {platform}/{source.identifier}: {e}"
        )
        # Track last_run error
        await self.source_repo.update_last_run(
            source.id, status="error", duration_ms=elapsed_ms, error=str(e)[:500],
        )
        return None, platform
```

**Step 3: Run existing tests**

```bash
cd /Users/songping/AI/project/opportunity-radar/backend
python -m pytest tests/ -v -x --timeout=30
```

**Step 4: Commit**

```bash
git add backend/src/app/repos/source_repo.py backend/src/app/services/pipeline.py
git commit -m "feat: track per-source collection stats in pipeline"
```

---

### Task 3: Backend admin API router

**Files:**
- Create: `backend/src/app/api/v1/admin_sources.py`
- Modify: `backend/src/app/main.py` (register router)
- Modify: `backend/src/app/services/pipeline_factory.py` (expose `_create_collectors`)

**Step 1: Expose collectors factory**

In `backend/src/app/services/pipeline_factory.py`, rename `_create_collectors` to `create_collectors` (remove underscore) to make it importable. Update references in the same file.

**Step 2: Create admin router**

Create `backend/src/app/api/v1/admin_sources.py`:

```python
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_source_repo
from app.auth import get_current_user_id
from app.repos.source_repo import SourceRepo
from app.services.pipeline_factory import create_collectors

router = APIRouter(prefix="/admin/sources", tags=["admin"])


@router.get("")
async def list_all_sources(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: SourceRepo = Depends(get_source_repo),
):
    """List all sources grouped by platform with last-run stats."""
    sources = await repo.list_all()

    platforms: dict[str, list[dict]] = {}
    for s in sources:
        entry = {
            "id": str(s.id),
            "name": s.name,
            "identifier": s.identifier,
            "tier": s.tier,
            "is_active": s.is_active,
            "config": s.config or {},
            "last_run": {
                "at": s.last_run_at.isoformat() if s.last_run_at else None,
                "post_count": s.last_run_post_count,
                "duration_ms": s.last_run_duration_ms,
                "status": s.last_run_status,
                "error": s.last_run_error,
            },
        }
        platforms.setdefault(s.platform, []).append(entry)

    return {
        "platforms": [
            {"platform": p, "sources": srcs}
            for p, srcs in sorted(platforms.items())
        ]
    }


class UpdateSourceRequest(BaseModel):
    name: str | None = None
    identifier: str | None = None
    tier: int | None = None
    is_active: bool | None = None
    config: dict | None = None


@router.patch("/{source_id}")
async def update_source(
    source_id: uuid.UUID,
    body: UpdateSourceRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: SourceRepo = Depends(get_source_repo),
):
    """Update a source's config, tier, active state, etc."""
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    source = await repo.update_admin(source_id, **updates)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")

    return {
        "id": str(source.id),
        "name": source.name,
        "config": source.config,
        "is_active": source.is_active,
    }


@router.post("/{source_id}/test")
async def test_source(
    source_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: SourceRepo = Depends(get_source_repo),
):
    """Run a test collection for a single source."""
    from sqlalchemy import select
    from app.models.source import Source

    source = await repo.get_by_id(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")

    collectors = create_collectors()
    collector = collectors.get(source.platform)
    if not collector:
        raise HTTPException(
            status_code=400,
            detail=f"No collector available for platform '{source.platform}'",
        )

    config = {
        "identifier": source.identifier,
        "hot_limit": (source.config or {}).get("hot_limit", 50),
        "new_limit": (source.config or {}).get("new_limit", 30),
    }
    if source.config:
        for key, value in source.config.items():
            if key not in config:
                config[key] = value

    t0 = time.monotonic()
    try:
        posts = await collector.collect(config)
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        # Update last_run stats
        await repo.update_last_run(
            source.id, status="success", post_count=len(posts), duration_ms=elapsed_ms,
        )

        return {
            "status": "success",
            "post_count": len(posts),
            "duration_ms": elapsed_ms,
            "posts": [
                {
                    "title": p.title[:200],
                    "url": p.url,
                    "score": p.score,
                    "num_comments": p.num_comments,
                    "source_id": p.source_id,
                }
                for p in posts
            ],
        }
    except Exception as e:
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        await repo.update_last_run(
            source.id, status="error", duration_ms=elapsed_ms, error=str(e)[:500],
        )
        return {
            "status": "error",
            "post_count": 0,
            "duration_ms": elapsed_ms,
            "error": str(e)[:500],
            "posts": [],
        }
```

**Step 3: Add `update_admin` and `get_by_id` to SourceRepo**

In `backend/src/app/repos/source_repo.py`, add:

```python
async def get_by_id(self, source_id: uuid.UUID) -> Source | None:
    stmt = select(Source).where(Source.id == source_id)
    result = await self.session.execute(stmt)
    return result.scalar_one_or_none()

async def update_admin(self, source_id: uuid.UUID, **kwargs) -> Source | None:
    """Update a source without user_id check (admin)."""
    source = await self.get_by_id(source_id)
    if source is None:
        return None
    for key, value in kwargs.items():
        setattr(source, key, value)
    await self.session.commit()
    await self.session.refresh(source)
    return source
```

**Step 4: Register router in main.py**

In `backend/src/app/main.py`, add import and include_router:

```python
from app.api.v1 import admin_sources
# ...
app.include_router(admin_sources.router, prefix="/api/v1")
```

**Step 5: Verify server starts**

```bash
cd /Users/songping/AI/project/opportunity-radar/backend
timeout 5 uvicorn app.main:app --app-dir src 2>&1 | head -20
```

**Step 6: Commit**

```bash
git add backend/src/app/api/v1/admin_sources.py backend/src/app/main.py backend/src/app/repos/source_repo.py backend/src/app/services/pipeline_factory.py
git commit -m "feat: add admin sources API (list, update, test)"
```

---

### Task 4: Backend tests for admin API

**Files:**
- Create: `backend/tests/api/test_admin_sources.py`

**Step 1: Write tests**

Create `backend/tests/api/test_admin_sources.py`:

```python
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient

# Test list sources
@pytest.mark.asyncio
async def test_list_all_sources(auth_client):
    """GET /admin/sources returns sources grouped by platform."""
    resp = await auth_client.get("/api/v1/admin/sources")
    assert resp.status_code == 200
    data = resp.json()
    assert "platforms" in data
    assert isinstance(data["platforms"], list)

# Test update source
@pytest.mark.asyncio
async def test_update_source_config(auth_client, sample_source_id):
    """PATCH /admin/sources/{id} updates config."""
    resp = await auth_client.patch(
        f"/api/v1/admin/sources/{sample_source_id}",
        json={"config": {"hot_limit": 200}},
    )
    assert resp.status_code == 200
    assert resp.json()["config"]["hot_limit"] == 200

# Test update nonexistent
@pytest.mark.asyncio
async def test_update_nonexistent_source(auth_client):
    """PATCH /admin/sources/{id} returns 404 for unknown id."""
    import uuid
    resp = await auth_client.patch(
        f"/api/v1/admin/sources/{uuid.uuid4()}",
        json={"config": {"hot_limit": 200}},
    )
    assert resp.status_code == 404
```

Note: Adapt fixtures (`auth_client`, `sample_source_id`) to match existing test patterns in `backend/tests/`. Check `backend/tests/conftest.py` for available fixtures.

**Step 2: Run tests**

```bash
cd /Users/songping/AI/project/opportunity-radar/backend
python -m pytest tests/api/test_admin_sources.py -v
```

**Step 3: Commit**

```bash
git add backend/tests/api/test_admin_sources.py
git commit -m "test: add admin sources API tests"
```

---

### Task 5: Frontend API types and endpoints

**Files:**
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/api/endpoints.ts`

**Step 1: Add types**

In `frontend/src/api/types.ts`, add at the end:

```typescript
// Admin Sources
export interface SourceLastRun {
  at: string | null;
  post_count: number | null;
  duration_ms: number | null;
  status: "success" | "error" | null;
  error: string | null;
}

export interface AdminSource {
  id: string;
  name: string;
  identifier: string;
  tier: number;
  is_active: boolean;
  config: Record<string, any>;
  last_run: SourceLastRun;
}

export interface AdminPlatform {
  platform: string;
  sources: AdminSource[];
}

export interface AdminSourcesResponse {
  platforms: AdminPlatform[];
}

export interface TestPost {
  title: string;
  url: string;
  score: number;
  num_comments: number;
  source_id: string;
}

export interface TestResult {
  status: "success" | "error";
  post_count: number;
  duration_ms: number;
  posts: TestPost[];
  error?: string;
}
```

**Step 2: Add API endpoints**

In `frontend/src/api/endpoints.ts`, add:

```typescript
import type { AdminSourcesResponse, TestResult } from "./types";

export const adminSourceApi = {
  list: () => api.get<AdminSourcesResponse>("/admin/sources"),
  update: (id: string, data: {
    name?: string;
    identifier?: string;
    tier?: number;
    is_active?: boolean;
    config?: Record<string, any>;
  }) => api.patch(`/admin/sources/${id}`, data),
  test: (id: string) => api.post<TestResult>(`/admin/sources/${id}/test`),
};
```

**Step 3: Commit**

```bash
cd /Users/songping/AI/project/opportunity-radar/frontend
git add src/api/types.ts src/api/endpoints.ts
git commit -m "feat: add admin sources API types and endpoints"
```

---

### Task 6: Frontend AdminSources page + routing

**Files:**
- Create: `frontend/src/pages/AdminSources.tsx`
- Modify: `frontend/src/App.tsx` (add route)
- Modify: `frontend/src/components/app-sidebar.tsx` (add nav item)
- Modify: `frontend/src/i18n/en.ts` (add translations)
- Modify: `frontend/src/i18n/zh.ts` (add translations)

**Step 1: Add i18n keys**

In `frontend/src/i18n/en.ts`, add to nav section:
```typescript
"nav.adminSources": "Source Admin",
```

And add a new `admin` section:
```typescript
admin: {
  title: "Data Source Management",
  subtitle: "Configure, monitor, and test data sources",
  platforms: "Platforms",
  activeCount: "{{active}}/{{total}} active",
  config: "Configuration",
  lastRun: "Last Run",
  noRun: "Never run",
  success: "Success",
  error: "Error",
  posts: "posts",
  duration: "{{ms}}ms",
  test: "Test",
  testing: "Testing...",
  edit: "Edit",
  save: "Save",
  cancel: "Cancel",
  viewPosts: "View all {{count}} posts",
  noCollector: "No collector available for this platform",
  updateSuccess: "Source updated",
  updateError: "Failed to update source",
},
```

Same structure in `frontend/src/i18n/zh.ts`:
```typescript
"nav.adminSources": "数据源管理",

admin: {
  title: "数据源管理",
  subtitle: "配置、监控和测试数据源",
  platforms: "平台",
  activeCount: "{{active}}/{{total}} 已启用",
  config: "配置",
  lastRun: "最近采集",
  noRun: "未运行过",
  success: "成功",
  error: "错误",
  posts: "条帖子",
  duration: "{{ms}}毫秒",
  test: "测试采集",
  testing: "测试中...",
  edit: "编辑",
  save: "保存",
  cancel: "取消",
  viewPosts: "查看全部 {{count}} 条帖子",
  noCollector: "该平台没有可用的采集器",
  updateSuccess: "数据源已更新",
  updateError: "更新数据源失败",
},
```

**Step 2: Create AdminSources page**

Create `frontend/src/pages/AdminSources.tsx` — main page component with:
- `useEffect` to fetch `adminSourceApi.list()` on mount
- Left panel: platform list with click handler to select platform
- Right panel: source cards for selected platform
- State: `platforms`, `selectedPlatform`, `loading`

```typescript
import { useState, useEffect, useCallback } from "react";
import { useTranslation } from "react-i18next";
import { adminSourceApi } from "@/api/endpoints";
import type { AdminPlatform } from "@/api/types";
import { PlatformList } from "@/components/admin/PlatformList";
import { SourceCard } from "@/components/admin/SourceCard";
import { Skeleton } from "@/components/ui/skeleton";

export default function AdminSources() {
  const { t } = useTranslation();
  const [platforms, setPlatforms] = useState<AdminPlatform[]>([]);
  const [selectedPlatform, setSelectedPlatform] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchSources = useCallback(async () => {
    try {
      const resp = await adminSourceApi.list();
      setPlatforms(resp.data.platforms);
      if (!selectedPlatform && resp.data.platforms.length > 0) {
        setSelectedPlatform(resp.data.platforms[0].platform);
      }
    } finally {
      setLoading(false);
    }
  }, []);  // selectedPlatform intentionally excluded

  useEffect(() => { void fetchSources(); }, [fetchSources]);

  const currentPlatform = platforms.find(p => p.platform === selectedPlatform);

  if (loading) {
    return <div className="p-6 space-y-4">{Array.from({length: 4}, (_, i) => <Skeleton key={i} className="h-32 w-full" />)}</div>;
  }

  return (
    <div className="flex h-full">
      {/* Left panel */}
      <div className="w-56 shrink-0 border-r p-4 overflow-y-auto">
        <h3 className="text-sm font-medium text-muted-foreground mb-3">{t("admin.platforms")}</h3>
        <PlatformList
          platforms={platforms}
          selected={selectedPlatform}
          onSelect={setSelectedPlatform}
        />
      </div>

      {/* Right panel */}
      <div className="flex-1 p-6 overflow-y-auto">
        <div className="mb-6">
          <h2 className="text-2xl font-bold">{t("admin.title")}</h2>
          <p className="text-sm text-muted-foreground">{t("admin.subtitle")}</p>
        </div>

        {currentPlatform && (
          <div className="space-y-4">
            {currentPlatform.sources.map(source => (
              <SourceCard
                key={source.id}
                source={source}
                onUpdated={fetchSources}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
```

**Step 3: Add route in App.tsx**

In `frontend/src/App.tsx`:
- Add lazy import: `const AdminSources = lazy(() => import("./pages/AdminSources"));`
- Add route inside `<Routes>`:
```tsx
<Route
  path="/admin/sources"
  element={
    <RequireAuth>
      <AppLayout>
        <AdminSources />
      </AppLayout>
    </RequireAuth>
  }
/>
```

**Step 4: Add sidebar nav item**

In `frontend/src/components/app-sidebar.tsx`:
- Import icon: `import { Settings2 } from "lucide-react";` (or appropriate icon)
- Add to `mainNavItems`:
```typescript
{ path: "/admin/sources", labelKey: "nav.adminSources", icon: Settings2 },
```

**Step 5: Verify frontend builds**

```bash
cd /Users/songping/AI/project/opportunity-radar/frontend
npm run build
```

**Step 6: Commit**

```bash
cd /Users/songping/AI/project/opportunity-radar/frontend
git add src/pages/AdminSources.tsx src/App.tsx src/components/app-sidebar.tsx src/i18n/en.ts src/i18n/zh.ts
git commit -m "feat: add AdminSources page with routing and navigation"
```

---

### Task 7: PlatformList component

**Files:**
- Create: `frontend/src/components/admin/PlatformList.tsx`

**Step 1: Create component**

```typescript
import { useTranslation } from "react-i18next";
import type { AdminPlatform } from "@/api/types";
import { cn } from "@/lib/utils";

// Platform display names and sort order
const PLATFORM_META: Record<string, { label: string; order: number }> = {
  hn: { label: "Hacker News", order: 1 },
  v2ex: { label: "V2EX", order: 2 },
  reddit: { label: "Reddit", order: 3 },
  github: { label: "GitHub", order: 4 },
  stackoverflow: { label: "Stack Overflow", order: 5 },
  devto: { label: "Dev.to", order: 6 },
  lobsters: { label: "Lobsters", order: 7 },
  producthunt: { label: "Product Hunt", order: 8 },
  discourse: { label: "Discourse", order: 9 },
  freelancer: { label: "Freelancer", order: 10 },
  lemmy: { label: "Lemmy", order: 11 },
  juejin: { label: "Juejin 掘金", order: 12 },
  sspai: { label: "SSPAI 少数派", order: 13 },
  rss: { label: "RSS", order: 14 },
  jike: { label: "Jike 即刻", order: 15 },
};

interface Props {
  platforms: AdminPlatform[];
  selected: string | null;
  onSelect: (platform: string) => void;
}

export function PlatformList({ platforms, selected, onSelect }: Props) {
  const { t } = useTranslation();

  const sorted = [...platforms].sort((a, b) => {
    const oa = PLATFORM_META[a.platform]?.order ?? 99;
    const ob = PLATFORM_META[b.platform]?.order ?? 99;
    return oa - ob;
  });

  return (
    <div className="space-y-1">
      {sorted.map(p => {
        const active = p.sources.filter(s => s.is_active).length;
        const total = p.sources.length;
        const meta = PLATFORM_META[p.platform];

        return (
          <button
            key={p.platform}
            onClick={() => onSelect(p.platform)}
            className={cn(
              "w-full flex items-center justify-between rounded-md px-3 py-2 text-sm transition-colors",
              selected === p.platform
                ? "bg-accent text-accent-foreground"
                : "hover:bg-muted"
            )}
          >
            <span className="font-medium truncate">
              {meta?.label ?? p.platform}
            </span>
            <span className="text-xs text-muted-foreground ml-2 shrink-0">
              {t("admin.activeCount", { active, total })}
            </span>
          </button>
        );
      })}
    </div>
  );
}
```

**Step 2: Verify it compiles**

```bash
cd /Users/songping/AI/project/opportunity-radar/frontend
npx tsc --noEmit
```

**Step 3: Commit**

```bash
git add frontend/src/components/admin/PlatformList.tsx
git commit -m "feat: add PlatformList component for admin sidebar"
```

---

### Task 8: SourceCard component (config display + toggle + last run)

**Files:**
- Create: `frontend/src/components/admin/SourceCard.tsx`

**Step 1: Create component**

This is the main card component showing:
- Header: source name + active toggle
- Config section: key-value display of config fields
- Last run section: timestamp, count, duration, status
- Action buttons: Edit, Test

```typescript
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { AdminSource, TestResult } from "@/api/types";
import { adminSourceApi } from "@/api/endpoints";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import { SourceConfigEditor } from "./SourceConfigEditor";
import { TestResultPanel } from "./TestResultPanel";

interface Props {
  source: AdminSource;
  onUpdated: () => void;
}

export function SourceCard({ source, onUpdated }: Props) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<TestResult | null>(null);

  const handleToggle = async (checked: boolean) => {
    await adminSourceApi.update(source.id, { is_active: checked });
    onUpdated();
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const resp = await adminSourceApi.test(source.id);
      setTestResult(resp.data);
    } catch (e: any) {
      setTestResult({
        status: "error",
        post_count: 0,
        duration_ms: 0,
        posts: [],
        error: e.message || "Unknown error",
      });
    } finally {
      setTesting(false);
      onUpdated();  // refresh last_run stats
    }
  };

  const lr = source.last_run;

  return (
    <div className="border rounded-lg p-4 space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h4 className="font-medium">{source.name}</h4>
          <p className="text-xs text-muted-foreground">
            {source.identifier} · tier {source.tier}
          </p>
        </div>
        <Switch checked={source.is_active} onCheckedChange={handleToggle} />
      </div>

      {/* Config */}
      {editing ? (
        <SourceConfigEditor
          source={source}
          onSaved={() => { setEditing(false); onUpdated(); }}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <div className="text-sm space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">{t("admin.config")}</span>
            <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
              {t("admin.edit")}
            </Button>
          </div>
          <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
            {Object.entries(source.config).map(([k, v]) => (
              <div key={k} className="flex justify-between">
                <span className="text-muted-foreground">{k}</span>
                <span className="font-mono">{String(v)}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Last Run */}
      <div className="text-sm">
        <span className="text-muted-foreground">{t("admin.lastRun")}: </span>
        {lr.status ? (
          <span className="text-xs">
            <Badge variant={lr.status === "success" ? "default" : "destructive"} className="mr-1">
              {lr.status === "success" ? t("admin.success") : t("admin.error")}
            </Badge>
            {lr.post_count ?? 0} {t("admin.posts")} ·{" "}
            {t("admin.duration", { ms: lr.duration_ms ?? 0 })} ·{" "}
            {lr.at ? new Date(lr.at).toLocaleString() : ""}
            {lr.error && <p className="text-xs text-destructive mt-1">{lr.error}</p>}
          </span>
        ) : (
          <span className="text-xs text-muted-foreground">{t("admin.noRun")}</span>
        )}
      </div>

      {/* Test */}
      <div>
        <Button
          size="sm"
          variant="outline"
          onClick={handleTest}
          disabled={testing}
        >
          {testing ? t("admin.testing") : t("admin.test")}
        </Button>
      </div>

      {testResult && <TestResultPanel result={testResult} />}
    </div>
  );
}
```

**Step 2: Commit**

```bash
git add frontend/src/components/admin/SourceCard.tsx
git commit -m "feat: add SourceCard component with config, stats, and test"
```

---

### Task 9: SourceConfigEditor component

**Files:**
- Create: `frontend/src/components/admin/SourceConfigEditor.tsx`

**Step 1: Create component**

Inline form that renders config fields as inputs. Number fields get number inputs, strings get text inputs.

```typescript
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { AdminSource } from "@/api/types";
import { adminSourceApi } from "@/api/endpoints";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface Props {
  source: AdminSource;
  onSaved: () => void;
  onCancel: () => void;
}

export function SourceConfigEditor({ source, onSaved, onCancel }: Props) {
  const { t } = useTranslation();
  const [config, setConfig] = useState<Record<string, any>>({ ...source.config });
  const [name, setName] = useState(source.name);
  const [tier, setTier] = useState(source.tier);
  const [saving, setSaving] = useState(false);

  const handleSave = async () => {
    setSaving(true);
    try {
      await adminSourceApi.update(source.id, { name, tier, config });
      onSaved();
    } finally {
      setSaving(false);
    }
  };

  const updateField = (key: string, raw: string) => {
    // Auto-detect number vs string
    const num = Number(raw);
    setConfig(prev => ({ ...prev, [key]: raw === "" ? "" : isNaN(num) ? raw : num }));
  };

  return (
    <div className="space-y-3 border rounded p-3 bg-muted/30">
      <div className="grid grid-cols-2 gap-3">
        <div>
          <Label className="text-xs">name</Label>
          <Input value={name} onChange={e => setName(e.target.value)} className="h-8 text-sm" />
        </div>
        <div>
          <Label className="text-xs">tier</Label>
          <Input type="number" value={tier} onChange={e => setTier(Number(e.target.value))} className="h-8 text-sm" />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        {Object.entries(config).map(([key, val]) => (
          <div key={key}>
            <Label className="text-xs">{key}</Label>
            <Input
              value={String(val)}
              onChange={e => updateField(key, e.target.value)}
              className="h-8 text-sm font-mono"
            />
          </div>
        ))}
      </div>

      <div className="flex gap-2">
        <Button size="sm" onClick={handleSave} disabled={saving}>
          {t("admin.save")}
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {t("admin.cancel")}
        </Button>
      </div>
    </div>
  );
}
```

**Step 2: Commit**

```bash
git add frontend/src/components/admin/SourceConfigEditor.tsx
git commit -m "feat: add SourceConfigEditor inline form component"
```

---

### Task 10: TestResultPanel component

**Files:**
- Create: `frontend/src/components/admin/TestResultPanel.tsx`

**Step 1: Create component**

Shows test result summary + collapsible full post list.

```typescript
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { TestResult } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { ChevronRight, ChevronDown, ExternalLink } from "lucide-react";

interface Props {
  result: TestResult;
}

export function TestResultPanel({ result }: Props) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="border rounded p-3 bg-muted/20 space-y-2">
      {/* Summary */}
      <div className="flex items-center gap-2 text-sm">
        <Badge variant={result.status === "success" ? "default" : "destructive"}>
          {result.status === "success" ? t("admin.success") : t("admin.error")}
        </Badge>
        <span>{result.post_count} {t("admin.posts")}</span>
        <span className="text-muted-foreground">·</span>
        <span className="text-muted-foreground">
          {t("admin.duration", { ms: result.duration_ms })}
        </span>
      </div>

      {result.error && (
        <p className="text-xs text-destructive">{result.error}</p>
      )}

      {/* Collapsible post list */}
      {result.posts.length > 0 && (
        <div>
          <button
            onClick={() => setExpanded(!expanded)}
            className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
          >
            {expanded ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
            {t("admin.viewPosts", { count: result.posts.length })}
          </button>

          {expanded && (
            <div className="mt-2 max-h-96 overflow-y-auto space-y-1 text-xs">
              {result.posts.map((post, i) => (
                <div key={post.source_id || i} className="flex items-start gap-2 py-1">
                  <span className="text-muted-foreground w-6 shrink-0 text-right">{i + 1}.</span>
                  <div className="min-w-0">
                    <a
                      href={post.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="hover:underline break-words"
                    >
                      {post.title}
                      <ExternalLink className="inline size-3 ml-1 opacity-50" />
                    </a>
                    <p className="text-muted-foreground truncate">{post.url}</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
```

**Step 2: Verify full build**

```bash
cd /Users/songping/AI/project/opportunity-radar/frontend
npm run build
```

**Step 3: Commit**

```bash
git add frontend/src/components/admin/TestResultPanel.tsx
git commit -m "feat: add TestResultPanel with collapsible post list"
```

---

### Task 11: End-to-end verification

**Step 1: Start backend**

```bash
cd /Users/songping/AI/project/opportunity-radar/backend
uvicorn app.main:app --reload --app-dir src &
```

**Step 2: Test API endpoints manually**

```bash
# Get a JWT token (adjust email/password)
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@test.com","password":"test"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# List sources
curl -s http://localhost:8000/api/v1/admin/sources \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool | head -30

# Test a source (use an ID from the list response)
curl -s -X POST http://localhost:8000/api/v1/admin/sources/<source-id>/test \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool | head -20
```

**Step 3: Start frontend and verify page**

```bash
cd /Users/songping/AI/project/opportunity-radar/frontend
npm run dev
# Navigate to http://localhost:5173/admin/sources
```

**Step 4: Final commit**

```bash
git add -A
git commit -m "feat: complete admin sources management page"
```
