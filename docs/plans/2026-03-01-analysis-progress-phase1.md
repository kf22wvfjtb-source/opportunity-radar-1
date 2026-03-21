# Analysis Progress Phase 1: Deep Research Style Progress Panel

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the minimal progress bar with a Deep Research-style timeline that shows real-time items (post titles, cluster names, opportunity scores) flowing through each pipeline stage.

**Architecture:** Backend enriches SSE progress events with an `items` array. Frontend renders a new `AnalysisProgress` component with stage timeline, expand/collapse, and item-level animations. The existing `stage/detail/current/total` fields remain unchanged for backward compatibility.

**Tech Stack:** FastAPI SSE (backend), React + Tailwind + framer-motion-free CSS animations (frontend)

---

### Task 1: Backend — Enrich progress callback signature

**Files:**
- Modify: `backend/src/app/services/pipeline.py:21` (ProgressCallback type)
- Modify: `backend/src/app/services/pipeline.py:78-80` (_progress helper in run_shared_stages)
- Modify: `backend/src/app/services/pipeline.py:216-218` (_progress helper in run_for_user)

**Step 1: Update ProgressCallback type and _progress helpers**

Change the callback type to accept an optional `items` parameter:

```python
# line 21 — replace existing type alias
ProgressCallback = Callable[
    [str, str, int, int],
    Coroutine[Any, Any, None],
]
```

becomes:

```python
ProgressCallback = Callable[..., Coroutine[Any, Any, None]]
```

Then update both `_progress` helpers to accept and forward `items`:

```python
# In run_shared_stages (line 78-80):
async def _progress(stage: str, detail: str, current: int = 0, total: int = 0, items: list[dict] | None = None):
    if progress_callback:
        await progress_callback(stage, detail, current, total, items=items)

# In run_for_user (line 216-218) — same pattern:
async def _progress(stage: str, detail: str, current: int = 0, total: int = 0, items: list[dict] | None = None):
    if progress_callback:
        await progress_callback(stage, detail, current, total, items=items)
```

**Step 2: Update analyze.py progress_callback to accept and forward items**

In `backend/src/app/api/v1/analyze.py:81-91`, update the callback:

```python
async def progress_callback(
    stage: str, detail: str, current: int = 0, total: int = 0,
    *, items: list[dict] | None = None,
):
    progress_data = {
        "stage": stage, "detail": detail,
        "current": current, "total": total,
    }
    if items is not None:
        progress_data["items"] = items
    run["progress"] = progress_data
    msg = {"event": "progress", "data": progress_data}
    for sub in run["subscribers"]:
        await sub.put(msg)
```

**Step 3: Verify backend starts**

Run: `cd backend && PYTHONPATH=src .venv/bin/python -c "from app.services.pipeline import ProgressCallback; print('OK')"`
Expected: `OK`

**Step 4: Commit**

```
feat: extend progress callback to support items array
```

---

### Task 2: Backend — Send items during collection stage

**Files:**
- Modify: `backend/src/app/services/pipeline.py:96-131` (_collect_one and results processing)

**Step 1: Track collected items and send them in progress events**

Replace the collection section (lines 96-131) to accumulate items and send them:

```python
# Before the gather, add a shared items list:
collect_items: list[dict] = []

async def _collect_one(source):
    nonlocal completed_count
    platform = source.platform
    collector = self.collectors.get(platform)
    if not collector:
        logger.warning(
            f"No collector for platform '{platform}', skipping {source.name}"
        )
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
    try:
        posts = await collector.collect(config)
        completed_count += 1
        collect_items.append({
            "status": "done",
            "label": f"{platform}/{source.identifier}",
            "meta": f"{len(posts)} posts",
        })
        await _progress(
            "collecting", f"{platform}/{source.identifier}",
            completed_count, total_sources,
            items=collect_items,
        )
        logger.info(
            f"Collected {len(posts)} posts from {platform}/{source.identifier}"
        )
        return posts, platform
    except Exception as e:
        completed_count += 1
        collect_items.append({
            "status": "done",
            "label": f"{platform}/{source.identifier}",
            "meta": "failed",
        })
        await _progress(
            "collecting", f"{platform}/{source.identifier} (failed)",
            completed_count, total_sources,
            items=collect_items,
        )
        logger.error(
            f"Failed to collect from {platform}/{source.identifier}: {e}"
        )
        return None, platform
```

**Step 2: Commit**

```
feat: send source items during collection progress
```

---

### Task 3: Backend — Send items during clustering and deep analysis stages

**Files:**
- Modify: `backend/src/app/services/pipeline.py:191-196` (clustering)
- Modify: `backend/src/app/services/pipeline.py:235-260` (deep analysis)
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py:230-322` (analyze_all on_progress)

**Step 1: Send cluster names after clustering completes**

After clustering (line 193), send items with cluster titles:

```python
# Step 5: Stage 2 - Cluster
await _progress("clustering", f"Clustering {len(filtered_posts)} posts", 0, 0)
clusters = await self.clusterer.cluster(filtered_posts)
# Send cluster results as items
cluster_items = [
    {"status": "done", "label": c.title, "meta": f"{len(c.posts)} posts"}
    for c in clusters
]
await _progress(
    "clustering", f"Formed {len(clusters)} clusters",
    len(clusters), len(clusters),
    items=cluster_items,
)
logger.info(
    f"Stage 2: {len(filtered_posts)} posts grouped into {len(clusters)} clusters"
)
```

**Step 2: Send items during deep analysis**

The deep analysis uses `on_progress` callback in `stage3_deep_analysis.py`. We need to change the callback to also pass items.

In `pipeline.py`, update the stage 3 progress callback (around line 249-250):

```python
analyze_items: list[dict] = []

async def _stage3_progress(current: int, total: int):
    await _progress("analyzing", "Deep analyzing clusters", current, total, items=analyze_items)
```

In `stage3_deep_analysis.py`, modify `analyze_all` to report which cluster is being analyzed.

In the `_deep_one` function (line 286-305), after a result is obtained, append to a shared list. But since `analyze_items` is in pipeline.py, we need a different approach.

Instead, modify the pipeline's `_stage3_progress` to build items from what we know. The simplest approach: pass a richer callback that `analyze_all` calls with item info.

Update `stage3_deep_analysis.py` `analyze_all` method's `on_progress` type to also accept optional item info:

```python
# In stage3_deep_analysis.py, _deep_one function (around line 286):
async def _deep_one(cluster: OpportunityCluster, qs: float) -> dict:
    nonlocal completed
    async with deep_semaphore:
        try:
            result = await self.analyze_cluster(cluster, preference_profile)
        except Exception as e:
            logger.error(f"Deep analysis failed for '{cluster.title}': {e}")
            result = {
                "title": cluster.title,
                "one_liner": cluster.summary,
                "pain_description": cluster.summary,
                "source_posts": [p.get("source_id") for p in cluster.posts],
                "overall_score": qs * 0.8,
                "verdict": "watch - Deep analysis failed, manual review needed",
            }
        completed += 1
        if on_progress:
            await on_progress(completed, total)
        return result
```

The key insight: we don't need to change stage3's internal callback signature. Instead, in `pipeline.py`, we wrap `_stage3_progress` to build items from the `shared_result.clusters` and the `completed` count.

Better approach — track items in pipeline.py using a closure:

```python
analyze_items: list[dict] = []
clusters_for_analysis = shared_result.clusters

async def _stage3_progress(current: int, total: int):
    # Build items from what we know: first `current` clusters are done
    # We don't know scores here, but we know titles
    if current > len(analyze_items):
        # A new cluster just completed — we don't have its score yet,
        # but we can show the title
        for i in range(len(analyze_items), min(current, len(clusters_for_analysis))):
            analyze_items.append({
                "status": "done",
                "label": clusters_for_analysis[i].title,
            })
    # Show next cluster as active if there is one
    items_to_send = list(analyze_items)
    if current < total and current < len(clusters_for_analysis):
        items_to_send.append({
            "status": "active",
            "label": clusters_for_analysis[current].title,
        })
    await _progress("analyzing", "Deep analyzing clusters", current, total, items=items_to_send)
```

Note: The cluster order in `analyze_all` after fast-scoring may differ from input order. But clusters are sorted by quick_score internally. For the progress display, showing "a cluster title" is good enough — exact order doesn't matter to the user.

**Step 3: Commit**

```
feat: send cluster and analysis items in progress events
```

---

### Task 4: Frontend — Create AnalysisProgress component

**Files:**
- Create: `frontend/src/components/AnalysisProgress.tsx`

**Step 1: Create the component**

```tsx
import { useState, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";
import { Check, Loader2, Circle, ChevronRight } from "lucide-react";

interface ProgressItem {
  status: "done" | "active" | "pending";
  label: string;
  meta?: string;
}

interface ProgressInfo {
  stage: string;
  detail: string;
  current: number;
  total: number;
  items?: ProgressItem[];
}

interface StageState {
  key: string;
  status: "pending" | "active" | "done";
  summary?: string;
  items: ProgressItem[];
  current: number;
  total: number;
  startedAt?: number;
  completedAt?: number;
}

const STAGE_ORDER = ["collecting", "filtering", "clustering", "analyzing", "report"];

interface Props {
  progress: ProgressInfo | null;
  triggering: boolean;
}

export default function AnalysisProgress({ progress, triggering }: Props) {
  const { t } = useTranslation();
  const [stages, setStages] = useState<StageState[]>(() =>
    STAGE_ORDER.map((key) => ({
      key,
      status: "pending",
      items: [],
      current: 0,
      total: 0,
    }))
  );
  const [expandedStage, setExpandedStage] = useState<string | null>(null);
  const prevStageRef = useRef<string | null>(null);

  // Reset stages when triggering starts
  useEffect(() => {
    if (triggering && !progress) {
      setStages(
        STAGE_ORDER.map((key) => ({
          key,
          status: "pending",
          items: [],
          current: 0,
          total: 0,
        }))
      );
      setExpandedStage(null);
      prevStageRef.current = null;
    }
  }, [triggering, progress]);

  // Update stages from progress events
  useEffect(() => {
    if (!progress) return;

    const { stage, detail, current, total, items } = progress;

    setStages((prev) => {
      const next = prev.map((s) => ({ ...s }));
      const activeIdx = STAGE_ORDER.indexOf(stage);

      for (let i = 0; i < next.length; i++) {
        if (i < activeIdx) {
          // Mark previous stages as done
          if (next[i].status !== "done") {
            next[i].status = "done";
            next[i].completedAt = Date.now();
          }
        } else if (i === activeIdx) {
          if (next[i].status === "pending") {
            next[i].startedAt = Date.now();
          }
          next[i].status = "active";
          next[i].current = current;
          next[i].total = total;
          if (items) {
            next[i].items = items;
          }
          next[i].summary = detail;
        }
        // stages after activeIdx stay pending
      }
      return next;
    });

    // Auto-expand current stage, collapse previous
    if (stage !== prevStageRef.current) {
      setExpandedStage(stage);
      prevStageRef.current = stage;
    }
  }, [progress]);

  if (!triggering) return null;

  function toggleExpand(key: string) {
    setExpandedStage((prev) => (prev === key ? null : key));
  }

  function formatDuration(start?: number, end?: number): string {
    if (!start) return "";
    const ms = (end ?? Date.now()) - start;
    const s = Math.round(ms / 1000);
    return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m${s % 60}s`;
  }

  return (
    <div className="rounded-2xl border border-border bg-card overflow-hidden">
      {stages.map((stage, idx) => {
        const isExpanded = expandedStage === stage.key;
        const isLast = idx === stages.length - 1;

        return (
          <div key={stage.key}>
            {/* Stage header row */}
            <button
              onClick={() => stage.status !== "pending" && toggleExpand(stage.key)}
              disabled={stage.status === "pending"}
              className={cn(
                "w-full flex items-center gap-3 px-4 py-3 text-left transition-colors",
                stage.status === "pending"
                  ? "opacity-40 cursor-default"
                  : "hover:bg-muted/50 cursor-pointer",
              )}
            >
              {/* Status icon */}
              <div className="shrink-0 w-5 h-5 flex items-center justify-center">
                {stage.status === "done" && (
                  <div className="w-5 h-5 rounded-full bg-emerald-500/15 flex items-center justify-center">
                    <Check className="w-3 h-3 text-emerald-500" />
                  </div>
                )}
                {stage.status === "active" && (
                  <Loader2 className="w-4 h-4 text-primary animate-spin" />
                )}
                {stage.status === "pending" && (
                  <Circle className="w-4 h-4 text-muted-foreground/40" />
                )}
              </div>

              {/* Stage name */}
              <span
                className={cn(
                  "text-sm font-medium",
                  stage.status === "done" && "text-foreground",
                  stage.status === "active" && "text-primary",
                  stage.status === "pending" && "text-muted-foreground",
                )}
              >
                {t(`dailyReport.stages.${stage.key}`, { defaultValue: stage.key })}
              </span>

              {/* Summary for done stages */}
              {stage.status === "done" && stage.summary && (
                <span className="text-xs text-muted-foreground truncate">
                  {stage.summary}
                </span>
              )}

              {/* Spacer */}
              <div className="flex-1" />

              {/* Counter for active stage */}
              {stage.status === "active" && stage.total > 0 && (
                <span className="text-xs text-muted-foreground tabular-nums">
                  {stage.current}/{stage.total}
                </span>
              )}

              {/* Duration */}
              {stage.status === "done" && stage.startedAt && (
                <span className="text-xs text-muted-foreground tabular-nums">
                  {formatDuration(stage.startedAt, stage.completedAt)}
                </span>
              )}

              {/* Expand chevron */}
              {stage.status !== "pending" && stage.items.length > 0 && (
                <ChevronRight
                  className={cn(
                    "w-3.5 h-3.5 text-muted-foreground transition-transform",
                    isExpanded && "rotate-90",
                  )}
                />
              )}
            </button>

            {/* Expanded items */}
            {isExpanded && stage.items.length > 0 && (
              <div className="px-4 pb-3">
                {/* Progress bar for active stage */}
                {stage.status === "active" && stage.total > 0 && (
                  <div className="w-full bg-muted rounded-full h-1 overflow-hidden mb-2 ml-8">
                    <div
                      className="bg-primary h-1 rounded-full transition-all duration-500 ease-out"
                      style={{
                        width: `${Math.round((stage.current / stage.total) * 100)}%`,
                      }}
                    />
                  </div>
                )}

                {/* Items list */}
                <div className="ml-8 space-y-1 max-h-48 overflow-y-auto">
                  {stage.items.slice(-8).map((item, i) => (
                    <div
                      key={`${item.label}-${i}`}
                      className={cn(
                        "flex items-center gap-2 text-xs animate-in fade-in slide-in-from-bottom-1 duration-300",
                      )}
                      style={{ animationDelay: `${i * 30}ms` }}
                    >
                      {item.status === "done" && (
                        <span className="text-emerald-500 shrink-0">✓</span>
                      )}
                      {item.status === "active" && (
                        <Loader2 className="w-3 h-3 text-primary animate-spin shrink-0" />
                      )}
                      <span
                        className={cn(
                          "truncate",
                          item.status === "active"
                            ? "text-foreground"
                            : "text-muted-foreground",
                        )}
                      >
                        {item.label}
                      </span>
                      {item.meta && (
                        <span className="text-muted-foreground/60 shrink-0">
                          {item.meta}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Indeterminate pulse for active stage with no total */}
            {isExpanded && stage.status === "active" && stage.total === 0 && (
              <div className="px-4 pb-3">
                <div className="w-full bg-muted rounded-full h-1 overflow-hidden ml-8">
                  <div
                    className="bg-primary h-1 rounded-full w-1/3"
                    style={{ animation: "pulse 2s ease-in-out infinite" }}
                  />
                </div>
              </div>
            )}

            {/* Divider */}
            {!isLast && <div className="border-t border-border" />}
          </div>
        );
      })}
    </div>
  );
}
```

**Step 2: Verify TypeScript compiles**

Run: `cd frontend && npx tsc --noEmit`
Expected: No errors

**Step 3: Commit**

```
feat: add AnalysisProgress component with stage timeline
```

---

### Task 5: Frontend — Integrate AnalysisProgress into DailyReport page

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx:33-38` (ProgressInfo interface)
- Modify: `frontend/src/pages/DailyReport.tsx:265-293` (no-report state)
- Modify: `frontend/src/pages/DailyReport.tsx:313-350` (in-report progress)

**Step 1: Update ProgressInfo to include items**

```typescript
// line 33-38 — add items field
interface ProgressInfo {
  stage: string;
  detail: string;
  current: number;
  total: number;
  items?: Array<{ status: "done" | "active" | "pending"; label: string; meta?: string }>;
}
```

**Step 2: Replace no-report progress with AnalysisProgress**

Import at top:
```typescript
import AnalysisProgress from "@/components/AnalysisProgress";
```

Replace the no-report state (lines 266-293):

```tsx
/* ────── No Report State ────── */
if (!report) {
  return (
    <div className="space-y-6 p-6">
      {triggering ? (
        <AnalysisProgress progress={progress} triggering={triggering} />
      ) : (
        <div className="text-center py-16">
          <FileText className="mx-auto h-16 w-16 text-muted-foreground mb-4" />
          <h3 className="text-xl font-semibold text-foreground mb-2">
            {t("dailyReport.noReport")}
          </h3>
          <p className="text-sm text-muted-foreground mb-6 max-w-md mx-auto">
            {t("dailyReport.noReportDesc")}
          </p>
          <Button
            onClick={handleTrigger}
            disabled={triggering}
            variant="default"
            size="default"
          >
            {t("dailyReport.runAnalysis")}
          </Button>
        </div>
      )}
    </div>
  );
}
```

**Step 3: Replace in-report progress bar with AnalysisProgress**

Replace lines 313-350 (the progress bar during re-analysis):

```tsx
{/* Progress panel during re-analysis */}
{triggering && (
  <AnalysisProgress progress={progress} triggering={triggering} />
)}
```

**Step 4: Remove the old ProgressBar sub-component**

Delete the `ProgressBar` function (lines 562-605) and its usage. It is no longer needed.

Also remove unused imports: `Loader2` may still be used elsewhere — check before removing.

**Step 5: Verify build**

Run: `cd frontend && npx tsc --noEmit && npx vite build`
Expected: No errors

**Step 6: Commit**

```
feat: integrate AnalysisProgress into DailyReport page
```

---

### Task 6: End-to-end manual test

**Step 1: Restart backend**

```bash
cd backend
kill $(pgrep -f uvicorn) 2>/dev/null
PYTHONPATH=src .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 &
```

**Step 2: Start frontend dev server**

```bash
cd frontend && npx vite --open
```

**Step 3: Test the flow**

1. Log in to the app
2. Navigate to Today page
3. Click "运行分析" (Run Analysis)
4. Verify:
   - Stage timeline appears with 5 stages
   - Collection stage expands and shows source items appearing one by one
   - When collection completes, it collapses to summary
   - Filtering stage activates with progress bar
   - Clustering stage shows cluster names after completion
   - Deep analysis stage shows items with titles as they complete
   - Report generation shows indeterminate pulse
   - On completion, report loads normally

**Step 4: Commit if any fixes needed**

```
fix: analysis progress adjustments from manual testing
```
