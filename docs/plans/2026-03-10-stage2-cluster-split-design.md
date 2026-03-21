# Stage 2 Clustering Quality: Split Large Clusters

**Date**: 2026-03-10
**Status**: Approved

## Problem

Stage 2 HAC clustering produces overly broad "super-clusters" that mix unrelated posts. Example: a 29-post cluster titled "面向教育者与自学者的轻量级AI代理编排工作台" actually contains OpenClaw product reviews, random ProductHunt AI agent launches, and only 1-2 education-related posts. Stage 3 then synthesizes a misleading opportunity from this mixed bag.

Root cause: HAC threshold 0.55 is too loose (55% cosine similarity), embedding context too short (300 chars), and the LLM review step can only merge clusters, never split them.

## Solution: Three-Layer Defense

All changes in `backend/src/app/analyzers/stage2_cluster.py`.

### 1. Tighten HAC Threshold (0.55 → 0.58)

Reduces the worst super-clusters from the source. Posts need 58% cosine similarity to cluster together.

### 2. Expand Embedding Context (300 → 800 chars)

`_build_embedding_text`: change `content[:300]` to `content[:800]`. More context = better semantic differentiation between posts that share surface-level keywords ("AI agent") but discuss different domains.

### 3. New LLM Split Step

New `_split_large_clusters` method inserted between LLM Name and LLM Review(merge) in the pipeline:

```
HAC → gate(top-30) → LLM Name → LLM Split(new) → LLM Review(merge) → output
```

**Trigger**: cluster post count > 8. Based on 2026-03-10 production data (25 clusters, sizes [29,27,18,13,12,10,9,8,6,...]), ~6 clusters would trigger.

**Input to LLM**: cluster title + summary + all post titles with source platform. No content bodies — keeps input ~1500 tokens per cluster.

**LLM prompt logic**:
- If posts are coherent (all about the same specific opportunity) → return `{"coherent": true}`
- If not → return sub_groups, each with a name and post index list (min 2 posts per sub_group)

**Post-split handling**:
- Each sub_group becomes a new `OpportunityCluster`
- Uses the sub_group `name` as the new cluster title (no re-naming LLM call)
- Summary set to placeholder (will be overwritten by Stage 3 anyway)
- Recompute `signal_score` for new clusters
- Posts not assigned to any sub_group are discarded (not made into single-post clusters)

**Model**: `fast` tier. ~2K tokens per call, ~6 calls = ~12K tokens total. ~25% cost increase over current Stage 2.

**Concurrency**: reuse `NAMING_CONCURRENCY` semaphore.

## Pipeline Flow (Updated)

```
Stage 2a: Embed (DashScope text-embedding-v4, 800-char context)
Stage 2b: HAC (threshold=0.58, average linkage)
Stage 2 gate: top-30 by signal_score
Stage 2c: LLM Name (batch naming of multi-post clusters)
Stage 2c.5: LLM Split (split clusters with >8 posts) ← NEW
Stage 2d: LLM Review/Merge (find "different tool, same pain")
Recompute signal_score, sort, output
```

## What Does NOT Change

- `signal_score` formula — unchanged
- `max_analysis_clusters` — stays at 30
- Review/merge step — unchanged (can still merge post-split clusters if they're truly duplicates)
- Other pipeline stages — unaffected
- SPLIT_POST_THRESHOLD = 8 — configurable but not exposed in settings

## Expected Impact

Based on 2026-03-10 production data (608 filtered posts → 25 clusters):
- 29-post super-cluster → splits into ~3-4 focused clusters of 5-8 posts
- Total cluster count: 25 → ~30-35
- Stage 3 source post relevance significantly improved
- Minimal cost increase (~12K tokens, fast model)
