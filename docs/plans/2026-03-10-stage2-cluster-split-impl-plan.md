# Stage 2 Cluster Split Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix Stage 2 super-cluster problem by tightening HAC threshold, expanding embedding context, and adding LLM-powered cluster splitting.

**Architecture:** Three changes in `stage2_cluster.py`: (1) HAC threshold 0.55→0.58, (2) embedding text 300→800 chars, (3) new `_split_large_clusters` method between naming and review steps.

**Tech Stack:** Python, scipy HAC, LLM (fast tier), numpy

**Spec:** `docs/plans/2026-03-10-stage2-cluster-split-design.md`

---

## File Map

- **Modify:** `backend/src/app/analyzers/stage2_cluster.py` — all three changes
- **Modify:** `backend/tests/analyzers/test_stage2.py` — new tests for split behavior

No new files. No DB changes. No frontend changes.

---

### Task 1: Update HAC threshold and embedding context

**Files:**
- Modify: `backend/src/app/analyzers/stage2_cluster.py:18` (HAC_THRESHOLD)
- Modify: `backend/src/app/analyzers/stage2_cluster.py:122` (_build_embedding_text)

- [ ] **Step 1: Update HAC_THRESHOLD**

In `stage2_cluster.py` line 18, change:
```python
HAC_THRESHOLD = 0.55
```
to:
```python
HAC_THRESHOLD = 0.58
```

- [ ] **Step 2: Update embedding context length**

In `stage2_cluster.py` line 122, change:
```python
        parts.append(content[:300])
```
to:
```python
        parts.append(content[:800])
```

- [ ] **Step 3: Run existing tests to verify nothing breaks**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2.py -v`
Expected: All 8 tests PASS. These tests use small clusters (<8 posts) so the threshold change doesn't affect them.

- [ ] **Step 4: Commit**

```bash
git add backend/src/app/analyzers/stage2_cluster.py
git commit -m "feat: tighten HAC threshold 0.55→0.58 and expand embedding context 300→800 chars"
```

---

### Task 2: Add split prompts and constant

**Files:**
- Modify: `backend/src/app/analyzers/stage2_cluster.py` — add constants after line 75

- [ ] **Step 1: Add SPLIT_POST_THRESHOLD and prompt constants**

After the `REVIEW_PROMPT` definition (line 75), add:

```python
SPLIT_POST_THRESHOLD = 8

SPLIT_SYSTEM_PROMPT = """你是产品机会分析师。判断一组帖子是否真的在讨论同一个具体的产品机会或痛点。"""

SPLIT_PROMPT = """簇标题: {cluster_title}
簇摘要: {cluster_summary}

帖子列表:
{posts_text}

判断这些帖子是否聚焦于同一个具体的产品机会/痛点。
- "同一个机会"意味着可以用一句话概括所有帖子的共同需求
- 如果帖子讨论的是不同产品、不同领域、或不同痛点，则不算同一个机会

如果所有帖子聚焦于同一机会，返回:
{{"coherent": true}}

如果不是，按子话题分组（每组至少2帖），返回:
{{"coherent": false, "sub_groups": [
  {{"name": "子话题的产品机会标题", "posts": [0, 1, 2]}},
  {{"name": "子话题的产品机会标题", "posts": [3, 4, 5]}}
]}}

规则:
- 每个子话题标题应描述一个具体的产品机会，不要太笼统
- 每组至少2帖，落单帖子可以不分配
- 只返回 JSON，不要其他内容"""
```

- [ ] **Step 2: Commit**

```bash
git add backend/src/app/analyzers/stage2_cluster.py
git commit -m "feat: add split step prompt constants for stage2 cluster splitting"
```

---

### Task 3: Write failing tests for split behavior

**Files:**
- Modify: `backend/tests/analyzers/test_stage2.py`

- [ ] **Step 1: Add test for split not triggered on small clusters**

Append to `test_stage2.py`:

```python
@pytest.mark.anyio
async def test_split_not_triggered_for_small_clusters():
    """Clusters with <=8 posts should not trigger the split step."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(6)
    embeddings = _make_embeddings(6, groups={0: [0, 1, 2], 1: [3, 4, 5]})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming
        json.dumps({"clusters": [
            {"index": 0, "title": "Cluster A", "summary": "Summary A"},
            {"index": 1, "title": "Cluster B", "summary": "Summary B"},
        ]}),
        # Stage 2d: review - no merges
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # Only 2 LLM calls (naming + review), no split call
    assert mock_llm.analyze.call_count == 2
    assert len(clusters) == 2
```

- [ ] **Step 2: Add test for split triggered on large cluster**

```python
@pytest.mark.anyio
async def test_split_triggered_for_large_cluster():
    """Clusters with >8 posts should be split into sub-clusters by LLM."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(12)
    # All 12 posts in one group
    embeddings = _make_embeddings(12, groups={0: list(range(12))})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming - 1 big cluster
        json.dumps({"clusters": [
            {"index": 0, "title": "AI Agent Tools", "summary": "Mixed AI tools"},
        ]}),
        # Stage 2c.5: split - break into 2 sub-clusters
        json.dumps({"coherent": False, "sub_groups": [
            {"name": "OpenClaw Product Reviews", "posts": [0, 1, 2, 3, 4]},
            {"name": "AI Agent Platforms", "posts": [5, 6, 7, 8, 9, 10, 11]},
        ]}),
        # Stage 2d: review - no merges
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # 3 LLM calls (naming + split + review)
    assert mock_llm.analyze.call_count == 3
    # Original 1 cluster split into 2
    multi = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi) == 2
    titles = {c.title for c in multi}
    assert "OpenClaw Product Reviews" in titles
    assert "AI Agent Platforms" in titles
```

- [ ] **Step 3: Add test for split returning coherent (no split needed)**

```python
@pytest.mark.anyio
async def test_split_coherent_cluster_unchanged():
    """If LLM says cluster is coherent, it should remain unchanged."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(10)
    embeddings = _make_embeddings(10, groups={0: list(range(10))})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming
        json.dumps({"clusters": [
            {"index": 0, "title": "Focused Cluster", "summary": "All about one thing"},
        ]}),
        # Stage 2c.5: split - coherent, no split
        json.dumps({"coherent": True}),
        # Stage 2d: review
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    assert mock_llm.analyze.call_count == 3
    multi = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi) == 1
    assert multi[0].title == "Focused Cluster"
    assert len(multi[0].posts) == 10
```

- [ ] **Step 4: Add test for split LLM failure graceful fallback**

```python
@pytest.mark.anyio
async def test_split_llm_failure_keeps_original_cluster():
    """If split LLM call fails, original cluster should be preserved."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(10)
    embeddings = _make_embeddings(10, groups={0: list(range(10))})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        # Stage 2c: naming
        json.dumps({"clusters": [
            {"index": 0, "title": "Big Cluster", "summary": "Summary"},
        ]}),
        # Stage 2c.5: split fails
        Exception("LLM timeout"),
        # Stage 2d: review
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    # Should gracefully fall back to original cluster
    multi = [c for c in clusters if len(c.posts) >= 2]
    assert len(multi) == 1
    assert multi[0].title == "Big Cluster"
    assert len(multi[0].posts) == 10
```

- [ ] **Step 5: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2.py -v -k "split"`
Expected: `test_split_triggered_for_large_cluster` FAILS (split method doesn't exist yet). The other split tests may fail or error too.

- [ ] **Step 6: Commit**

```bash
git add backend/tests/analyzers/test_stage2.py
git commit -m "test: add failing tests for stage2 cluster split behavior"
```

---

### Task 4: Implement _split_large_clusters method

**Files:**
- Modify: `backend/src/app/analyzers/stage2_cluster.py` — add method to `OpportunityClusterer` class

- [ ] **Step 1: Add `_split_large_clusters` method**

Add after the `_review_and_merge` method (after line 274):

```python
    async def _split_large_clusters(
        self, clusters: list[OpportunityCluster], posts: list[dict]
    ) -> list[OpportunityCluster]:
        """Split clusters with >SPLIT_POST_THRESHOLD posts using LLM sub-topic detection."""
        result: list[OpportunityCluster] = []
        split_tasks = []

        for i, cluster in enumerate(clusters):
            if len(cluster.posts) <= SPLIT_POST_THRESHOLD:
                result.append(cluster)
                continue
            split_tasks.append((i, cluster))

        if not split_tasks:
            return clusters

        logger.info(
            f"Stage 2c.5: Splitting {len(split_tasks)} clusters with >{SPLIT_POST_THRESHOLD} posts"
        )

        semaphore = asyncio.Semaphore(NAMING_CONCURRENCY)

        async def _split_one(cluster: OpportunityCluster) -> list[OpportunityCluster]:
            async with semaphore:
                post_lines = []
                for j, p in enumerate(cluster.posts):
                    src = p.get("source", "unknown")
                    title = p.get("title", "")[:100]
                    post_lines.append(f"[{j}] [{src}] {title}")
                posts_text = "\n".join(post_lines)

                prompt = SPLIT_PROMPT.format(
                    cluster_title=cluster.title,
                    cluster_summary=cluster.summary,
                    posts_text=posts_text,
                )

                try:
                    response = await self.llm.analyze(
                        prompt=prompt,
                        model="fast",
                        system_prompt=SPLIT_SYSTEM_PROMPT,
                        response_format={"type": "json_object"},
                    )
                    data = extract_json(response)

                    if data.get("coherent", False):
                        logger.info(
                            f"  Cluster '{cluster.title[:40]}' ({len(cluster.posts)} posts): coherent, keeping as-is"
                        )
                        return [cluster]

                    sub_groups = data.get("sub_groups", [])
                    if not sub_groups:
                        return [cluster]

                    new_clusters = []
                    for sg in sub_groups:
                        sg_posts = sg.get("posts", [])
                        sg_name = sg.get("name", "Unnamed sub-cluster")
                        if len(sg_posts) < 2:
                            continue

                        # Map local indices back to original post indices
                        sg_actual_posts = []
                        sg_actual_indices = []
                        for local_idx in sg_posts:
                            if 0 <= local_idx < len(cluster.posts):
                                sg_actual_posts.append(cluster.posts[local_idx])
                                sg_actual_indices.append(cluster.post_indices[local_idx])

                        if len(sg_actual_posts) < 2:
                            continue

                        pain_types = [p.get("pain_type", "") for p in sg_actual_posts if p.get("pain_type")]
                        dominant_pain = max(set(pain_types), key=pain_types.count) if pain_types else ""

                        new_clusters.append(OpportunityCluster(
                            title=sg_name,
                            summary=f"Sub-cluster from '{cluster.title[:50]}'",
                            post_indices=sg_actual_indices,
                            posts=sg_actual_posts,
                            pain_type=dominant_pain,
                        ))

                    if new_clusters:
                        logger.info(
                            f"  Cluster '{cluster.title[:40]}' ({len(cluster.posts)} posts) "
                            f"→ split into {len(new_clusters)} sub-clusters"
                        )
                        return new_clusters
                    return [cluster]

                except Exception as e:
                    logger.warning(f"  Split failed for '{cluster.title[:40]}': {e}. Keeping as-is.")
                    return [cluster]

        split_results = await asyncio.gather(*[_split_one(c) for _, c in split_tasks])

        for sub_clusters in split_results:
            result.extend(sub_clusters)

        return result
```

- [ ] **Step 2: Wire split step into `cluster()` method**

In the `cluster()` method, after Stage 2c naming (after line 379) and before Stage 2d review (line 382), insert the split step:

Find this block (around lines 378-382):
```python
        named_via_llm = sum(1 for i in range(len(clusters)) if i in name_map)
        logger.info(f"Stage 2c: Named {len(clusters)} clusters ({named_via_llm} via LLM)")

        # Stage 2d: LLM review and merge (only gated clusters)
        clusters = await self._review_and_merge(clusters)
```

Insert between the logger.info and the Stage 2d comment:
```python
        named_via_llm = sum(1 for i in range(len(clusters)) if i in name_map)
        logger.info(f"Stage 2c: Named {len(clusters)} clusters ({named_via_llm} via LLM)")

        # Stage 2c.5: LLM split large clusters
        pre_split_count = len(clusters)
        clusters = await self._split_large_clusters(clusters, posts)
        if len(clusters) != pre_split_count:
            logger.info(f"Stage 2c.5: {pre_split_count} → {len(clusters)} clusters after splitting")

        # Stage 2d: LLM review and merge (only gated clusters)
        clusters = await self._review_and_merge(clusters)
```

- [ ] **Step 3: Run all tests**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2.py -v`
Expected: All 12 tests PASS (8 existing + 4 new split tests).

- [ ] **Step 4: Commit**

```bash
git add backend/src/app/analyzers/stage2_cluster.py
git commit -m "feat: add LLM split step for large clusters in stage2 pipeline"
```

---

### Task 5: Final verification and deploy

- [ ] **Step 1: Run full backend test suite**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests pass.

- [ ] **Step 2: Commit any remaining changes**

- [ ] **Step 3: Deploy to production server**

```bash
scp backend/src/app/analyzers/stage2_cluster.py root@<YOUR_SERVER_IP>:/tmp/stage2_cluster.py
ssh root@<YOUR_SERVER_IP> "docker cp /tmp/stage2_cluster.py <CONTAINER_NAME>:/app/src/app/analyzers/stage2_cluster.py && docker restart <CONTAINER_NAME>"
```

Verify backend is running:
```bash
ssh root@<YOUR_SERVER_IP> "docker ps --filter name=<CONTAINER_NAME> --format '{{.Status}}'"
```
Expected: `Up X seconds`

- [ ] **Step 4: Commit all and tag**

```bash
git add -A
git commit -m "feat: stage2 cluster split — fix super-cluster problem

- HAC threshold 0.55→0.58
- Embedding context 300→800 chars
- New LLM split step for clusters >8 posts
- 4 new tests for split behavior"
```
