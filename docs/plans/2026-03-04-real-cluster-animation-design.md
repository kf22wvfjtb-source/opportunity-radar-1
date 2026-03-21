# Real Cluster Animation Design

**Date:** 2026-03-04
**Status:** Approved

## Problem

The clustering visualization in `AnalysisAnimation.tsx` is hardcoded: 5 fixed clusters, 50 random points, static labels. It ignores the real SSE data from the pipeline.

## Solution

Remove simulation mode entirely. Drive the canvas clustering animation from real SSE `items` data.

### Data Source

SSE clustering complete event:
```json
{
  "stage": "clustering",
  "detail": "Formed 5 clusters",
  "current": 5, "total": 5,
  "items": [
    {"status": "done", "label": "CI/CD Pipeline Fix", "meta": "8 posts"},
    {"status": "done", "label": "API Docs Generator", "meta": "5 posts"}
  ]
}
```

### Changes

1. **New state: `clusterItems: Array<{label: string, postCount: number}>`** — parsed from SSE items
2. **Delete simulation mode** — remove `startSimulation()`, `CLUSTER_LABELS`, `SAMPLE_POSTS`, `HOOK_CARDS`, all simulation timers
3. **Rewrite `drawClusters()`**:
   - Read cluster count N from `clusterItems`
   - Points per cluster = parsed post count from `meta`
   - Cluster centers auto-arranged in circle layout
   - Halo radius scales with post count
   - Before data arrives: random floating dots (waiting state)
4. **Error handling** — SSE failure shows error + retry, no simulation fallback
5. **Other stage animations** — keep structure, remove simulation timer dependencies
