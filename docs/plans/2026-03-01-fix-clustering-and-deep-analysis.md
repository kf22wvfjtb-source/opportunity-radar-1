# Fix Clustering & Deep Analysis Pipeline — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix the two pipeline bottlenecks — clustering silent failure and deep analysis slowness — so the full pipeline completes in ~2-3 minutes instead of 60+.

**Architecture:** Batched clustering with cross-batch merge pass; two-phase deep analysis using fast model scoring to gate expensive standard model calls.

**Tech Stack:** Python 3.12, asyncio, existing `LLMProvider` abstraction (no new dependencies)

---

### Task 1: Batched clustering — tests

**Files:**
- Modify: `backend/tests/analyzers/test_stage2.py`

**Step 1: Write test for batched clustering with >20 posts**

Add to `test_stage2.py`:

```python
@pytest.mark.anyio
async def test_cluster_batches_large_input():
    """When >20 posts, clustering splits into batches and merges results."""
    mock_llm = AsyncMock()

    # Batch 1 (posts 0-19) returns 2 clusters
    batch1_response = json.dumps({
        "clusters": [
            {"title": "CI Pipeline Issues", "summary": "Slow CI builds", "post_indices": [0, 5, 10]},
            {"title": "API Documentation", "summary": "Bad API docs", "post_indices": [1, 3]},
        ]
    })
    # Batch 2 (posts 20-24) returns 2 clusters
    batch2_response = json.dumps({
        "clusters": [
            {"title": "CI Build Speed", "summary": "CI too slow", "post_indices": [0, 2]},
            {"title": "Testing Frameworks", "summary": "Need better testing", "post_indices": [1]},
        ]
    })
    # Merge pass: merges "CI Pipeline Issues" + "CI Build Speed"
    merge_response = json.dumps({
        "merge_groups": [[0, 2]],
        "titles": {"0": "CI/CD Pipeline Speed"}
    })

    mock_llm.analyze.side_effect = [batch1_response, batch2_response, merge_response]

    clusterer = OpportunityClusterer(llm=mock_llm)
    posts = [
        {"source_id": str(i), "title": f"Post {i}", "content": f"Content {i}",
         "top_comments": [], "filter_keywords": ["test"], "source": "reddit", "community": "r_test", "pain_type": "pain_point"}
        for i in range(25)
    ]

    clusters = await clusterer.cluster(posts)

    # 2 batch calls + 1 merge call = 3 LLM calls
    assert mock_llm.analyze.call_count == 3
    # After merge: "CI Pipeline Issues" + "CI Build Speed" merged into 1 => 3 unique clusters
    assert len(clusters) == 3
    # Merged cluster should contain posts from both batches
    ci_cluster = next(c for c in clusters if "CI" in c.title)
    assert len(ci_cluster.posts) >= 3  # posts from batch1 + batch2
```

**Step 2: Write test for batch fallback isolation**

```python
@pytest.mark.anyio
async def test_cluster_batch_failure_isolated():
    """If one batch fails, only that batch falls back to 1:1. Others stay grouped."""
    mock_llm = AsyncMock()

    # Batch 1 succeeds with 2 clusters
    batch1_response = json.dumps({
        "clusters": [
            {"title": "Good Cluster", "summary": "Works fine", "post_indices": list(range(20))},
        ]
    })
    # Batch 2 fails (bad JSON)
    batch2_response = "not valid json at all"
    # Merge pass on 1 good cluster + 5 fallback clusters = 6 clusters
    merge_response = json.dumps({"merge_groups": [], "titles": {}})

    mock_llm.analyze.side_effect = [batch1_response, batch2_response, merge_response]

    clusterer = OpportunityClusterer(llm=mock_llm)
    posts = [
        {"source_id": str(i), "title": f"Post {i}", "content": "",
         "top_comments": [], "filter_keywords": [], "source": "reddit", "community": "test", "pain_type": ""}
        for i in range(25)
    ]

    clusters = await clusterer.cluster(posts)

    # Batch 1: 1 cluster (20 posts). Batch 2: 5 fallback clusters (1 each). Merge: no merges.
    assert len(clusters) == 6
    # The good cluster should have all 20 posts
    big_cluster = max(clusters, key=lambda c: len(c.posts))
    assert len(big_cluster.posts) == 20
```

**Step 3: Write test for merge failure graceful degradation**

```python
@pytest.mark.anyio
async def test_cluster_merge_failure_uses_unmerged():
    """If the merge LLM call fails, use unmerged batch results."""
    mock_llm = AsyncMock()

    batch_response = json.dumps({
        "clusters": [
            {"title": "Cluster A", "summary": "Summary A", "post_indices": list(range(20))},
        ]
    })
    # Merge call fails
    merge_fail = "completely broken response"

    mock_llm.analyze.side_effect = [batch_response, merge_fail]

    clusterer = OpportunityClusterer(llm=mock_llm)
    posts = [
        {"source_id": str(i), "title": f"Post {i}", "content": "",
         "top_comments": [], "filter_keywords": [], "source": "hn", "community": "show", "pain_type": ""}
        for i in range(20)  # exactly 1 batch, so 1 batch call + 1 merge call
    ]

    # <=20 posts won't batch (handled by existing single-call path), so use 21
    posts.append({"source_id": "20", "title": "Post 20", "content": "",
                  "top_comments": [], "filter_keywords": [], "source": "hn", "community": "show", "pain_type": ""})

    clusters = await clusterer.cluster(posts)

    # Should still return clusters from batch (just unmerged)
    assert len(clusters) >= 1
    assert any(c.title == "Cluster A" for c in clusters)
```

**Step 4: Write test that small inputs (<= 20) use single LLM call (no batching)**

```python
@pytest.mark.anyio
async def test_cluster_small_input_no_batching():
    """Posts <= BATCH_SIZE should use a single LLM call, no merge pass."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "clusters": [
            {"title": "Cluster 1", "summary": "S1", "post_indices": [0, 1]},
            {"title": "Cluster 2", "summary": "S2", "post_indices": [2]},
        ]
    })

    clusterer = OpportunityClusterer(llm=mock_llm)
    posts = [
        {"source_id": str(i), "title": f"Post {i}", "content": "",
         "top_comments": [], "filter_keywords": [], "source": "reddit", "community": "test", "pain_type": ""}
        for i in range(3)
    ]

    clusters = await clusterer.cluster(posts)

    # Only 1 LLM call (no merge needed for single batch)
    assert mock_llm.analyze.call_count == 1
    assert len(clusters) == 2
```

**Step 5: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2.py -v`
Expected: New tests FAIL (old tests should still PASS)

---

### Task 2: Batched clustering — implementation

**Files:**
- Modify: `backend/src/app/analyzers/stage2_cluster.py`

**Step 1: Add logger, constants, and merge prompt**

Add at the top of the file (after the existing imports):

```python
import asyncio
import logging

logger = logging.getLogger(__name__)

BATCH_SIZE = 20
```

Add the merge prompt after `STAGE2_PROMPT`:

```python
STAGE2_MERGE_PROMPT = """You are given a list of opportunity clusters that were identified from different batches of forum posts. Some clusters may describe the same underlying problem or opportunity. Merge duplicates.

Clusters:
{clusters_text}

Rules:
- Only merge clusters that clearly describe the SAME underlying problem
- "Slow CI" and "Build pipeline speed" = same, merge them
- "Slow CI" and "Bad API docs" = different, do NOT merge
- When merging, keep the better title or write an improved one

Respond ONLY with valid JSON (no markdown, no code blocks):
{{
  "merge_groups": [[0, 3], [1, 5]],
  "titles": {{"0": "Improved title for merged group 0+3"}}
}}

merge_groups: list of lists. Each inner list contains cluster indices that should be merged.
titles: optional new title for the first index in each merge group.
Clusters not in any merge_group stay as-is."""
```

**Step 2: Rewrite the `cluster` method**

Replace the `cluster` method body (lines 74-129) with:

```python
    @observe(name="stage2-cluster")
    async def cluster(self, posts: list[dict]) -> list[OpportunityCluster]:
        if not posts:
            return []

        if len(posts) <= 2:
            return [
                OpportunityCluster(
                    title=post["title"],
                    summary=f"Pain point from: {post['title']}",
                    post_indices=[i],
                    posts=[post],
                )
                for i, post in enumerate(posts)
            ]

        # Single batch path (no merge needed)
        if len(posts) <= BATCH_SIZE:
            return await self._cluster_batch(posts, offset=0)

        # Multi-batch path
        batches = [
            posts[i : i + BATCH_SIZE] for i in range(0, len(posts), BATCH_SIZE)
        ]
        logger.info(f"Clustering {len(posts)} posts in {len(batches)} batches of <={BATCH_SIZE}")

        semaphore = asyncio.Semaphore(3)

        async def _run_batch(batch_posts: list[dict], offset: int) -> list[OpportunityCluster]:
            async with semaphore:
                return await self._cluster_batch(batch_posts, offset=offset)

        batch_tasks = []
        offset = 0
        for batch in batches:
            batch_tasks.append(_run_batch(batch, offset))
            offset += len(batch)

        batch_results = await asyncio.gather(*batch_tasks)
        all_clusters: list[OpportunityCluster] = []
        for clusters in batch_results:
            all_clusters.extend(clusters)

        logger.info(f"Batches produced {len(all_clusters)} intermediate clusters, starting merge")

        if len(all_clusters) <= 1:
            return all_clusters

        return await self._merge_clusters(all_clusters)
```

**Step 3: Add `_cluster_batch` helper**

```python
    async def _cluster_batch(self, posts: list[dict], offset: int = 0) -> list[OpportunityCluster]:
        """Cluster a single batch of posts. offset is the global index of posts[0]."""
        posts_text = self._format_posts(posts)
        prompt = STAGE2_PROMPT.format(posts_text=posts_text)

        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="standard",
                system_prompt=STAGE2_SYSTEM_PROMPT,
            )
            data = extract_json(response)
            clusters = []
            for c in data.get("clusters", []):
                local_indices = c.get("post_indices", [])
                global_indices = [offset + i for i in local_indices if i < len(posts)]
                cluster = OpportunityCluster(
                    title=c.get("title", "Untitled Opportunity"),
                    summary=c.get("summary", ""),
                    post_indices=global_indices,
                    posts=[posts[i] for i in local_indices if i < len(posts)],
                )
                clusters.append(cluster)
            return clusters
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            logger.warning(
                f"Clustering batch (offset={offset}, size={len(posts)}) failed: {e}. "
                f"Falling back to 1:1 mapping."
            )
            return [
                OpportunityCluster(
                    title=post["title"],
                    summary=f"Pain point from: {post['title']}",
                    post_indices=[offset + i],
                    posts=[post],
                )
                for i, post in enumerate(posts)
            ]
```

**Step 4: Add `_merge_clusters` helper**

```python
    async def _merge_clusters(self, clusters: list[OpportunityCluster]) -> list[OpportunityCluster]:
        """Merge semantically similar clusters from different batches."""
        clusters_text = "\n".join(
            f"[{i}] Title: {c.title}\n    Summary: {c.summary}\n    Posts: {len(c.posts)}"
            for i, c in enumerate(clusters)
        )
        prompt = STAGE2_MERGE_PROMPT.format(clusters_text=clusters_text)

        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=STAGE2_SYSTEM_PROMPT,
            )
            data = extract_json(response)
            merge_groups: list[list[int]] = data.get("merge_groups", [])
            titles: dict = data.get("titles", {})

            if not merge_groups:
                return clusters

            merged_indices: set[int] = set()
            result: list[OpportunityCluster] = []

            for group in merge_groups:
                valid = [idx for idx in group if 0 <= idx < len(clusters)]
                if len(valid) < 2:
                    continue
                primary = valid[0]
                merged_posts = []
                merged_post_indices = []
                for idx in valid:
                    merged_indices.add(idx)
                    merged_posts.extend(clusters[idx].posts)
                    merged_post_indices.extend(clusters[idx].post_indices)

                new_title = titles.get(str(primary), clusters[primary].title)
                pain_types = [p.get("pain_type") for p in merged_posts if p.get("pain_type")]
                result.append(OpportunityCluster(
                    title=new_title,
                    summary=clusters[primary].summary,
                    post_indices=merged_post_indices,
                    posts=merged_posts,
                    pain_type=max(set(pain_types), key=pain_types.count) if pain_types else "",
                ))

            # Add un-merged clusters
            for i, c in enumerate(clusters):
                if i not in merged_indices:
                    result.append(c)

            logger.info(f"Merge: {len(clusters)} clusters -> {len(result)} after merging")
            return result
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            logger.warning(f"Cluster merge failed: {e}. Using unmerged results.")
            return clusters
```

**Step 5: Run tests**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2.py -v`
Expected: ALL tests PASS (both old and new)

**Step 6: Commit**

```bash
git add backend/src/app/analyzers/stage2_cluster.py backend/tests/analyzers/test_stage2.py
git commit -m "fix: batch clustering to avoid prompt overflow and silent fallback"
```

---

### Task 3: Fast scoring in deep analysis — tests

**Files:**
- Modify: `backend/tests/analyzers/test_stage3.py`

**Step 1: Write test for fast scoring + top-N selection**

```python
@pytest.mark.anyio
async def test_analyze_all_fast_scores_then_deep_analyzes():
    """analyze_all should fast-score all clusters, then deep-analyze top N."""
    mock_llm = AsyncMock()

    # 3 fast-score responses
    fast_responses = [
        json.dumps({"quick_score": 85, "reason": "Strong pain"}),
        json.dumps({"quick_score": 40, "reason": "Weak signal"}),
        json.dumps({"quick_score": 72, "reason": "Moderate pain"}),
    ]
    # 2 deep analysis responses (top 2 by score: cluster 0=85, cluster 2=72)
    deep_responses = [
        json.dumps(_make_valid_response(title="High Score Opp")),
        json.dumps(_make_valid_response(title="Medium Score Opp")),
    ]

    mock_llm.analyze.side_effect = fast_responses + deep_responses

    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_make_cluster(f"Cluster {i}") for i in range(3)]

    results = await analyzer.analyze_all(clusters, max_deep_analyze=2)

    # 3 fast calls + 2 deep calls = 5 total
    assert mock_llm.analyze.call_count == 5
    # Should return 3 results (2 deep + 1 skeleton)
    assert len(results) == 3

    # The deep-analyzed ones should have full fields
    deep_results = [r for r in results if r.get("category")]
    assert len(deep_results) == 2

    # The skipped one should be a skeleton with quick_score
    skeletons = [r for r in results if not r.get("category")]
    assert len(skeletons) == 1
    assert "quick_score" in skeletons[0]
```

**Step 2: Write test that fast scoring uses fast model tier**

```python
@pytest.mark.anyio
async def test_fast_score_uses_fast_model():
    """Fast scoring should use the 'fast' model tier, not 'standard'."""
    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = [
        json.dumps({"quick_score": 80, "reason": "Good"}),
        json.dumps(_make_valid_response()),
    ]

    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_make_cluster("Test")]

    await analyzer.analyze_all(clusters, max_deep_analyze=25)

    # First call should be fast scoring with model="fast"
    first_call = mock_llm.analyze.call_args_list[0]
    assert first_call[1]["model"] == "fast"
    # Second call should be deep analysis with model="standard"
    second_call = mock_llm.analyze.call_args_list[1]
    assert second_call[1]["model"] == "standard"
```

**Step 3: Write test that small cluster count skips no clusters**

```python
@pytest.mark.anyio
async def test_analyze_all_small_count_analyzes_all():
    """When cluster count <= max_deep_analyze, all get deep analysis."""
    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = [
        json.dumps({"quick_score": 70, "reason": "OK"}),
        json.dumps({"quick_score": 60, "reason": "OK"}),
        json.dumps(_make_valid_response(title="Opp 1")),
        json.dumps(_make_valid_response(title="Opp 2")),
    ]

    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_make_cluster("C1"), _make_cluster("C2")]

    results = await analyzer.analyze_all(clusters, max_deep_analyze=25)

    # 2 fast + 2 deep = 4 calls; all clusters deep-analyzed
    assert mock_llm.analyze.call_count == 4
    assert len(results) == 2
    assert all(r.get("category") for r in results)
```

**Step 4: Write test for progress callback with two phases**

```python
@pytest.mark.anyio
async def test_analyze_all_progress_callback_two_phases():
    """Progress callback should report both scoring and analysis phases."""
    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = [
        json.dumps({"quick_score": 80, "reason": "Good"}),
        json.dumps(_make_valid_response()),
    ]

    progress_calls = []
    async def mock_progress(current, total):
        progress_calls.append((current, total))

    analyzer = DeepAnalyzer(llm=mock_llm)
    await analyzer.analyze_all([_make_cluster("C1")], on_progress=mock_progress, max_deep_analyze=25)

    # Should have at least 1 progress call from deep analysis phase
    assert len(progress_calls) >= 1
```

**Step 5: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3.py -v`
Expected: New tests FAIL (old tests should still PASS since `analyze_all` signature is backward-compatible)

---

### Task 4: Fast scoring in deep analysis — implementation

**Files:**
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py`

**Step 1: Add fast scoring prompt and constants**

Add after the existing imports / before the `STAGE3_SYSTEM_PROMPT`:

```python
MAX_DEEP_ANALYZE = 25

QUICK_SCORE_PROMPT = """Rate this opportunity cluster's potential on a 0-100 scale. Be fast and decisive.

Title: {title}
Summary: {summary}
Number of posts: {post_count}
Sample post titles: {sample_titles}

Respond ONLY with valid JSON:
{{"quick_score": 0-100, "reason": "One sentence justification"}}"""
```

**Step 2: Add `quick_score` method to `DeepAnalyzer`**

```python
    async def quick_score(self, cluster: OpportunityCluster) -> float:
        """Fast-score a cluster using the fast model. Returns 0-100."""
        sample_titles = "; ".join(p.get("title", "") for p in cluster.posts[:5])
        prompt = QUICK_SCORE_PROMPT.format(
            title=cluster.title,
            summary=cluster.summary,
            post_count=len(cluster.posts),
            sample_titles=sample_titles,
        )
        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=None,
            )
            data = extract_json(response)
            return float(data.get("quick_score", 0))
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.warning(f"Quick score failed for '{cluster.title}': {e}")
            # Fallback: score by post count (more posts = higher default score)
            return min(len(cluster.posts) * 10, 50)
```

**Step 3: Rewrite `analyze_all` method**

Replace the `analyze_all` method (lines 195-221) with:

```python
    @observe(name="stage3-deep-analysis")
    async def analyze_all(
        self,
        clusters: list[OpportunityCluster],
        preference_profile: str = "",
        concurrency: int = 5,
        on_progress: Callable[[int, int], Coroutine[Any, Any, None]] | None = None,
        max_deep_analyze: int = MAX_DEEP_ANALYZE,
    ) -> list[dict]:
        """Score all clusters with fast model, then deep-analyze top N."""
        if not clusters:
            return []

        # Phase 1: Fast scoring
        score_semaphore = asyncio.Semaphore(10)

        async def _score_one(cluster: OpportunityCluster) -> tuple[OpportunityCluster, float]:
            async with score_semaphore:
                score = await self.quick_score(cluster)
                return cluster, score

        scored = await asyncio.gather(*[_score_one(c) for c in clusters])
        scored_sorted = sorted(scored, key=lambda x: x[1], reverse=True)

        # Phase 2: Select top N for deep analysis
        to_analyze = scored_sorted[:max_deep_analyze]
        to_skip = scored_sorted[max_deep_analyze:]

        if to_skip:
            logger.info(
                f"Fast scoring: analyzing top {len(to_analyze)}, "
                f"skipping {len(to_skip)} low-scoring clusters"
            )

        # Phase 3: Deep analysis on selected clusters
        analyze_semaphore = asyncio.Semaphore(concurrency)
        completed = 0
        total = len(to_analyze)

        async def _analyze_one(cluster: OpportunityCluster, quick_score: float) -> dict:
            nonlocal completed
            async with analyze_semaphore:
                result = await self.analyze_cluster(cluster, preference_profile)
                result["quick_score"] = quick_score
                completed += 1
                if on_progress:
                    await on_progress(completed, total)
                return result

        deep_results = await asyncio.gather(
            *[_analyze_one(c, s) for c, s in to_analyze]
        )

        # Phase 4: Build skeleton results for skipped clusters
        skeleton_results = []
        for cluster, score in to_skip:
            skeleton_results.append({
                "title": cluster.title,
                "one_liner": cluster.summary,
                "category": "",
                "pain_description": cluster.summary,
                "source_posts": [p.get("source_id") for p in cluster.posts],
                "overall_score": score * 0.8,  # Rough estimate from quick_score
                "quick_score": score,
                "verdict": "watch - Not deep-analyzed (below threshold)",
            })

        return list(deep_results) + skeleton_results
```

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3.py -v`
Expected: ALL tests PASS (both old and new)

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage3_deep_analysis.py backend/tests/analyzers/test_stage3.py
git commit -m "feat: fast-score clusters before deep analysis to limit LLM calls"
```

---

### Task 5: Update pipeline progress messages

**Files:**
- Modify: `backend/src/app/services/pipeline.py`

**Step 1: Update clustering progress to show batch progress**

In `run_shared_stages` method, replace lines 191-193:

```python
        # Step 5: Stage 2 - Cluster (now with batching)
        async def _stage2_progress(stage: str, detail: str, current: int = 0, total: int = 0):
            await _progress("clustering", detail, current, total)

        await _progress("clustering", f"Clustering {len(filtered_posts)} posts", 0, 0)
        clusters = await self.clusterer.cluster(filtered_posts)
```

Note: The clusterer itself does not currently accept a progress callback. This is an optional enhancement — for now the existing single progress message before clustering starts is adequate. The clusterer runs fast after batching (<20s).

**Step 2: Update deep analysis progress to show two phases**

In `run_for_user` method, replace lines 236-256:

```python
        # Stage 3: Deep analysis with fast scoring + deep analysis
        await _progress(
            "analyzing",
            f"Scoring {len(shared_result.clusters)} clusters",
            0, len(shared_result.clusters),
        )

        preference = await self.preference_repo.get_current(user_id=user_id)
        preference_profile = (
            preference.merged_profile
            if preference and preference.merged_profile
            else ""
        )

        async def _stage3_progress(current: int, total: int):
            await _progress("analyzing", "Deep analyzing clusters", current, total)

        opportunity_dicts = await self.deep_analyzer.analyze_all(
            shared_result.clusters,
            preference_profile=preference_profile,
            on_progress=_stage3_progress,
        )
```

**Step 3: Run existing pipeline tests**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py -v`
Expected: PASS

**Step 4: Commit**

```bash
git add backend/src/app/services/pipeline.py
git commit -m "fix: update pipeline progress messages for batched clustering"
```

---

### Task 6: Integration verification

**Step 1: Run full test suite**

Run: `cd backend && python -m pytest --tb=short -q`
Expected: All tests PASS

**Step 2: Manual smoke test via API**

Start the backend if not running, then trigger analysis:

```bash
# Get a token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@test.com","password":"test123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Check status
curl -s http://localhost:8000/api/v1/analyze/status \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

If no pipeline is running, trigger via the browser UI and verify:
- Clustering stage completes in <20 seconds
- Deep analysis stage shows reasonable cluster count (~12-20, not 73)
- Full pipeline completes in ~2-5 minutes

**Step 3: Final commit with all changes**

```bash
git add -A
git commit -m "fix: pipeline clustering + deep analysis performance

- Batch clustering: split posts into batches of 20, cluster independently, then merge
- Fast scoring: use fast model to score clusters before expensive deep analysis
- Isolated batch failures: one batch failing doesn't break others
- Logging: all fallback paths now emit warnings instead of being silent

Fixes: 73 posts → 73 clusters (should be ~12-20)
Performance: 60+ min → ~2-3 min"
```
