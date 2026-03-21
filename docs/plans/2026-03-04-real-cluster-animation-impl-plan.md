# Real Cluster Animation Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Remove simulation mode from AnalysisAnimation and drive the clustering canvas visualization from real SSE pipeline data.

**Architecture:** Single-file refactor of `AnalysisAnimation.tsx`. Replace hardcoded cluster data with SSE-driven state. The `drawClusters()` canvas function reads from a new `clusterItemsRef` that holds `{label, postCount}[]` parsed from SSE items. Cluster centers are auto-arranged in a circle layout that adapts to any cluster count (1-20). Each cluster's dot count equals its real post count (capped for visual clarity). Before data arrives, dots float randomly as a waiting animation.

**Tech Stack:** React, Canvas API, TypeScript

---

### Task 1: Add `clusterItems` state and ref, update SSE parser

**Files:**
- Modify: `frontend/src/components/onboarding/AnalysisAnimation.tsx`

**Step 1: Add new state and ref**

After line 258 (`clusterNames` state), add a new state + ref for structured cluster items:

```typescript
const [clusterItems, setClusterItems] = useState<Array<{label: string, postCount: number}>>([]);
```

Add a ref after line 264:

```typescript
const clusterItemsRef = useRef<Array<{label: string, postCount: number}>>([]);
useEffect(() => { clusterItemsRef.current = clusterItems; }, [clusterItems]);
```

**Step 2: Update SSE clustering handler**

In the SSE `progress` event handler (around line 413), update the clustering block to parse `meta` into `postCount`:

```typescript
if (data.stage === "clustering") {
  setClusterNames(labels);
  // Parse structured cluster data with post counts
  if (data.items && data.items.length > 0) {
    const items = data.items
      .filter((it) => it.label)
      .map((it) => ({
        label: it.label,
        postCount: it.meta ? parseInt(it.meta.match(/(\d+)/)?.[1] || "1", 10) : 1,
      }));
    setClusterItems(items);
  }
}
```

**Step 3: Verify build**

Run: `cd frontend && npm run build`
Expected: PASS (no type errors)

---

### Task 2: Delete simulation mode

**Files:**
- Modify: `frontend/src/components/onboarding/AnalysisAnimation.tsx`

**Step 1: Remove fake data constants**

Delete these constants entirely:
- `SAMPLE_POSTS` (lines 99-140)
- `CLUSTER_LABELS` (lines 142-148)
- `HOOK_CARDS` (lines 150-154)

**Step 2: Remove simulation state and function**

Delete:
- `simulatingRef` (line 280)
- `simTimers` ref (line 283)
- `startSimulation` callback (lines 285-369 — the entire function)

**Step 3: Remove simulation fallback in SSE error handler**

In the SSE error handler (around lines 473-496), replace `startSimulation()` calls with error state. Change the error handler to:

```typescript
es.addEventListener("error", (e) => {
  const me = e as MessageEvent;
  if (me.data) {
    try {
      const payload = JSON.parse(me.data) as { message?: string };
      console.warn("Pipeline error:", payload.message);
      setStatusText(payload.message || "Pipeline error");
    } catch { /* ignore */ }
  }
  es.close();
  eventSourceRef.current = null;
});
```

**Step 4: Clean up connectToStream dependency**

Remove `startSimulation` from the `useCallback` dependency of `connectToStream` (line 496). Also remove the `simTimers` cleanup in the effect teardown (line 504).

**Step 5: Remove fallbacks in helper functions**

Update `getPostLabel` to not fall back to `SAMPLE_POSTS`:
```typescript
const getPostLabel = (index: number) => {
  const titles = postTitlesRef.current;
  return titles.length > 0 ? titles[index % titles.length] : "";
};
```

Update `getClusterLabel` to not fall back to `CLUSTER_LABELS`:
```typescript
const getClusterLabel = (index: number) => {
  const names = clusterNamesRef.current;
  return names.length > 0 ? names[index % names.length] : "";
};
```

Update `getProfileLines` to not use fake facts:
```typescript
const getProfileLines = () => {
  const facts = userFactsRef.current;
  return facts.length > 0
    ? facts.slice(0, 3).map((f) => f.length > 25 ? f.slice(0, 24) + "…" : f)
    : [];
};
```

**Step 6: Remove HOOK_CARDS fallback in hook page (state 4)**

In the JSX around line 1321, the `topOpportunities` rendering falls back to `HOOK_CARDS`. Remove the fallback:

```typescript
{(topOpportunities.length > 0
  ? topOpportunities.slice(0, 3).map((opp) => ({
      score: opp.overall_score.toFixed(1),
      title: opp.title,
      desc: opp.one_liner,
      icon: opp.category === "automation" ? Zap : opp.category === "design" ? Palette : Code,
      tags: [opp.category ? `#${opp.category}` : "#opportunity", opp.verdict ? `#${opp.verdict}` : ""].filter(Boolean),
    }))
  : []
).map((card) => {
```

Also remove fallbacks in the stats line (around line 1302):
```typescript
<span className="text-[#ccc]">{stats.totalPosts}</span>
{" "}posts{" · "}
<span className="text-[#ccc]">{stats.filteredPosts}</span>
{" "}filtered{" · "}
<span className="text-[#ccc]">{stats.clusters}</span>
{" "}clusters{" · "}
<span className="text-amber-400 font-medium">{stats.matched} match your profile</span>
```

**Step 7: Verify build**

Run: `cd frontend && npm run build`
Expected: PASS (no references to deleted constants)

**Step 8: Commit**

```bash
git add frontend/src/components/onboarding/AnalysisAnimation.tsx
git commit -m "refactor: remove simulation mode and hardcoded data from AnalysisAnimation"
```

---

### Task 3: Rewrite `drawClusters()` to use real data

**Files:**
- Modify: `frontend/src/components/onboarding/AnalysisAnimation.tsx`

**Step 1: Rewrite the cluster drawing function**

Replace the entire `drawClusters()` function (lines 865-951) and its preceding variable declarations (lines 866-868) with:

```typescript
/* ── State 2: Clustering ─────────────────────────────────────── */
const clusterPoints: ClusterPoint[] = [];
const clusterCenters: { x: number; y: number; label: string; postCount: number }[] = [];
let clusterInited = false;
// Floating dots shown before real data arrives
const waitingDots: Array<{ x: number; y: number; vx: number; vy: number; alpha: number }> = [];
let waitingInited = false;

function drawClusters() {
  const items = clusterItemsRef.current;

  // ── Waiting state: no cluster data yet → floating dots ──
  if (items.length === 0) {
    if (!waitingInited) {
      for (let i = 0; i < 30; i++) {
        waitingDots.push({
          x: cx + (Math.random() - 0.5) * W * 0.6,
          y: cy + (Math.random() - 0.5) * H * 0.5,
          vx: (Math.random() - 0.5) * 0.4,
          vy: (Math.random() - 0.5) * 0.4,
          alpha: 0.2 + Math.random() * 0.3,
        });
      }
      waitingInited = true;
    }
    for (const d of waitingDots) {
      d.x += d.vx;
      d.y += d.vy;
      // Bounce off edges
      if (d.x < cx - W * 0.35 || d.x > cx + W * 0.35) d.vx *= -1;
      if (d.y < cy - H * 0.3 || d.y > cy + H * 0.3) d.vy *= -1;
      ctx!.beginPath();
      ctx!.arc(d.x, d.y, 2.5, 0, Math.PI * 2);
      ctx!.fillStyle = `rgba(167, 139, 250, ${d.alpha})`;
      ctx!.fill();
    }
    return;
  }

  // ── Real data: initialize clusters from SSE items ──
  if (!clusterInited) {
    const n = items.length;
    const layoutRadius = Math.min(W, H) * 0.28;

    // Arrange cluster centers in a circle (or centered if only 1)
    for (let i = 0; i < n; i++) {
      const angle = (Math.PI * 2 * i) / n - Math.PI / 2;
      const x = n === 1 ? cx : cx + Math.cos(angle) * layoutRadius;
      const y = n === 1 ? cy : cy + Math.sin(angle) * layoutRadius;
      clusterCenters.push({ x, y, label: items[i].label, postCount: items[i].postCount });
    }

    // Spawn points per cluster — cap at 15 dots per cluster for readability
    for (let ci = 0; ci < n; ci++) {
      const count = Math.min(items[ci].postCount, 15);
      const spread = 20 + Math.sqrt(count) * 12;
      for (let j = 0; j < count; j++) {
        const tx = clusterCenters[ci].x + (Math.random() - 0.5) * spread * 2;
        const ty = clusterCenters[ci].y + (Math.random() - 0.5) * spread * 2;
        // Start from waiting dot position or random scatter
        const startX = waitingDots.length > 0
          ? waitingDots[clusterPoints.length % waitingDots.length].x
          : cx + (Math.random() - 0.5) * W * 0.8;
        const startY = waitingDots.length > 0
          ? waitingDots[clusterPoints.length % waitingDots.length].y
          : cy + (Math.random() - 0.5) * H * 0.7;
        clusterPoints.push({
          x: isReview ? tx : startX,
          y: isReview ? ty : startY,
          targetX: tx,
          targetY: ty,
          cluster: ci,
          alpha: 0.7,
        });
      }
    }
    clusterInited = true;
  }

  // Animate points toward their cluster
  for (const p of clusterPoints) {
    p.x = lerp(p.x, p.targetX, 0.03);
    p.y = lerp(p.y, p.targetY, 0.03);
  }

  // Draw cluster halos — radius scales with post count
  for (const c of clusterCenters) {
    const haloR = 30 + Math.sqrt(c.postCount) * 15;
    const haloGrad = ctx!.createRadialGradient(c.x, c.y, 5, c.x, c.y, haloR);
    haloGrad.addColorStop(0, "rgba(167, 139, 250, 0.12)");
    haloGrad.addColorStop(0.6, "rgba(167, 139, 250, 0.04)");
    haloGrad.addColorStop(1, "rgba(167, 139, 250, 0)");
    ctx!.beginPath();
    ctx!.arc(c.x, c.y, haloR, 0, Math.PI * 2);
    ctx!.fillStyle = haloGrad;
    ctx!.fill();

    // Label — cluster name + post count
    ctx!.font = "bold 11px ui-sans-serif, system-ui, sans-serif";
    ctx!.fillStyle = "rgba(167, 139, 250, 0.8)";
    ctx!.textAlign = "center";
    ctx!.fillText(c.label, c.x, c.y - haloR + 10);
    ctx!.font = "9px ui-sans-serif, system-ui, sans-serif";
    ctx!.fillStyle = "rgba(167, 139, 250, 0.5)";
    ctx!.fillText(`${c.postCount} posts`, c.x, c.y - haloR + 24);
    ctx!.textAlign = "start";
  }

  // Draw intra-cluster lines
  for (let i = 0; i < clusterPoints.length; i++) {
    for (let j = i + 1; j < clusterPoints.length; j++) {
      if (clusterPoints[i].cluster !== clusterPoints[j].cluster) continue;
      const dx = clusterPoints[i].x - clusterPoints[j].x;
      const dy = clusterPoints[i].y - clusterPoints[j].y;
      const d = Math.sqrt(dx * dx + dy * dy);
      if (d < 80) {
        ctx!.beginPath();
        ctx!.moveTo(clusterPoints[i].x, clusterPoints[i].y);
        ctx!.lineTo(clusterPoints[j].x, clusterPoints[j].y);
        ctx!.strokeStyle = `rgba(167, 139, 250, ${0.08 * (1 - d / 80)})`;
        ctx!.lineWidth = 0.5;
        ctx!.stroke();
      }
    }
  }

  // Draw points
  for (const p of clusterPoints) {
    ctx!.beginPath();
    ctx!.arc(p.x, p.y, 3, 0, Math.PI * 2);
    ctx!.fillStyle = `rgba(167, 139, 250, ${p.alpha})`;
    ctx!.fill();
  }
}
```

**Step 2: Verify build**

Run: `cd frontend && npm run build`
Expected: PASS

**Step 3: Commit**

```bash
git add frontend/src/components/onboarding/AnalysisAnimation.tsx
git commit -m "feat: drive clustering animation from real SSE data with dynamic layout"
```

---

### Task 4: Update matching stage to use real data only

**Files:**
- Modify: `frontend/src/components/onboarding/AnalysisAnimation.tsx`

**Step 1: Update drawMatching init**

In `drawMatching()` (around line 957), the match cards init uses `HOOK_CARDS` as fallback. Update to use real data only:

```typescript
function drawMatching() {
  if (!matchInited) {
    const cardW = Math.min(160, W * 0.2);
    const cardH = 70;
    const opps = clusterNamesRef.current.length > 0
      ? clusterNamesRef.current.slice(0, 3).map((name, i) => ({
          title: name, score: 9.5 - i * 0.3,
        }))
      : [];
    if (opps.length === 0) {
      matchInited = true;
      return;
    }
    const startY = cy - ((opps.length * (cardH + 20)) / 2);
    for (let i = 0; i < opps.length; i++) {
      matchCards.push({
        x: cx + W * 0.12,
        y: startY + i * (cardH + 20),
        w: cardW,
        h: cardH,
        label: opps[i].title,
        score: opps[i].score,
        pulse: Math.random() * Math.PI * 2,
      });
    }
    matchInited = true;
  }
  if (matchCards.length === 0) return;
  // ... rest of drawMatching unchanged
```

**Step 2: Verify build**

Run: `cd frontend && npm run build`
Expected: PASS

**Step 3: Commit**

```bash
git add frontend/src/components/onboarding/AnalysisAnimation.tsx
git commit -m "refactor: remove hardcoded fallbacks from matching animation"
```

---

### Task 5: Final cleanup and verify

**Files:**
- Modify: `frontend/src/components/onboarding/AnalysisAnimation.tsx`

**Step 1: Remove unused imports**

Check if `Zap`, `Code`, `Palette` icons are still used after removing `HOOK_CARDS`. They're still referenced in the state-4 hook page JSX for category icons on `topOpportunities`, so keep them.

**Step 2: Verify full build**

Run: `cd frontend && npm run build`
Expected: PASS (clean build, no warnings about unused vars)

**Step 3: Manual verification**

Run: `cd frontend && npm run dev`
Expected: Dev server starts. Navigate to onboarding flow — the animation should:
- Stage 0-1: Work as before (radar + funnel) with real SSE data
- Stage 2: Show floating dots while waiting, then animate to real clusters when SSE data arrives
- Stage 3: Show match cards from real cluster names
- Stage 4: Show real opportunity cards (or empty if no data)

**Step 4: Commit**

```bash
git add frontend/src/components/onboarding/AnalysisAnimation.tsx
git commit -m "chore: final cleanup of real cluster animation"
```
