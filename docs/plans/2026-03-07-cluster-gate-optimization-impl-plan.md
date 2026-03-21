# Cluster Gate Optimization — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Reduce pipeline analysis from 254→~30 clusters via Stage 1 opportunity scoring + signal-based cluster ranking + truncation gate, cutting time from ~130min→<15min and cost from ¥3→<¥0.50 while maintaining quality through intelligent ranking.

**Architecture:** Stage 1 adds a 1-5 `opportunity_score` per post (piggybacking on existing LLM call, near-zero cost). Stage 2 lowers HAC threshold (0.62→0.55) for better grouping, then computes a `signal_score` per cluster combining post_count + avg_opportunity_score + log-dampened engagement. Clusters are sorted by signal_score and truncated to top-N (configurable, default 30) before entering Stage 3. Single-post clusters skip evidence extraction (use post content directly). quick_score LLM calls are eliminated (replaced by signal_score).

**Tech Stack:** Existing LLM provider (fast tier), numpy/scipy for clustering, math.log1p for engagement dampening.

---

### Task 1: Stage 1 — Add opportunity_score to FilterResult and schemas

**Files:**
- Modify: `backend/src/app/analyzers/stage1_filter.py:16-21,71-73,82-89,92-131,183-192,246-252,315-320`
- Modify: `backend/tests/analyzers/test_stage1.py`

**Step 1: Write the test**

Add to `backend/tests/analyzers/test_stage1.py`:

```python
@pytest.mark.anyio
async def test_filter_batch_includes_opportunity_score():
    """Verify opportunity_score is parsed from LLM and attached to passing posts."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "results": [
            {"index": 0, "has_pain_point": True, "keywords": ["automation"],
             "pain_type": "pain_point", "opportunity_score": 4},
            {"index": 1, "has_pain_point": False, "keywords": [],
             "pain_type": "", "opportunity_score": 0},
        ]
    })

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {"source_id": "1", "source": "reddit", "community": "webdev",
         "title": "Need automation tool", "content": "I manually do X every week",
         "top_comments": [], "score": 50, "num_comments": 10},
        {"source_id": "2", "source": "reddit", "community": "webdev",
         "title": "Fun meme", "content": "haha",
         "top_comments": [], "score": 500, "num_comments": 100},
    ]

    filtered = await rf.filter_batch(posts)
    assert len(filtered) == 1
    assert filtered[0]["opportunity_score"] == 4


@pytest.mark.anyio
async def test_filter_batch_clamps_opportunity_score():
    """Verify out-of-range scores are clamped to 0-5."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "results": [
            {"index": 0, "has_pain_point": True, "keywords": ["test"],
             "pain_type": "pain_point", "opportunity_score": 9},
        ]
    })

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {"source_id": "1", "source": "hn", "community": "",
         "title": "Test", "content": "Test content",
         "top_comments": [], "score": 0, "num_comments": 0},
    ]

    filtered = await rf.filter_batch(posts)
    assert filtered[0]["opportunity_score"] == 5  # clamped
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/analyzers/test_stage1.py::test_filter_batch_includes_opportunity_score tests/analyzers/test_stage1.py::test_filter_batch_clamps_opportunity_score -v`
Expected: FAIL — `opportunity_score` not in filtered post dict.

**Step 3: Implement — Update FilterResult dataclass**

In `backend/src/app/analyzers/stage1_filter.py`, update the FilterResult dataclass (line 16-21):

```python
@dataclass
class FilterResult:
    has_pain_point: bool
    keywords: list[str]
    pain_type: str
    source_id: str
    opportunity_score: int = 0  # 1-5 for passing posts, 0 for rejected
```

**Step 4: Implement — Update JSON schemas**

Update `_SINGLE_RESULT_SCHEMA` (line 92-105):

```python
_SINGLE_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "has_pain_point": {"type": "boolean"},
        "keywords": {"type": "array", "items": {"type": "string"}},
        "pain_type": {
            "type": "string",
            "enum": ["pain_point", "solution_request", "willingness_to_pay",
                     "feature_request", "workaround", "market_validation", ""],
        },
        "opportunity_score": {"type": "integer"},
    },
    "required": ["has_pain_point", "keywords", "pain_type", "opportunity_score"],
    "additionalProperties": False,
}
```

Update `_BATCH_RESULT_SCHEMA` (line 107-131):

```python
_BATCH_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "has_pain_point": {"type": "boolean"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                    "pain_type": {
                        "type": "string",
                        "enum": ["pain_point", "solution_request", "willingness_to_pay",
                                 "feature_request", "workaround", "market_validation", ""],
                    },
                    "opportunity_score": {"type": "integer"},
                },
                "required": ["index", "has_pain_point", "keywords", "pain_type", "opportunity_score"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["results"],
    "additionalProperties": False,
}
```

Note: also added `"market_validation"` to the batch schema enum — it was missing (pre-existing bug).

**Step 5: Implement — Update prompts**

Update `STAGE1_PROMPT` (line 61-74) — add `opportunity_score` to the response format:

```python
STAGE1_PROMPT = """Does this post contain any product opportunity signal? Look for pain points, unmet needs, market validation, or demand signals.

Platform: {platform}
Community: {community}
Engagement: {score} upvotes, {num_comments} comments
Title: {title}
Content: {content}
Top Comments: {comments}

Respond ONLY with valid JSON (no markdown, no code blocks):
{{"has_pain_point": true/false, "keywords": ["keyword1", "keyword2"], "pain_type": "pain_point|solution_request|willingness_to_pay|feature_request|workaround|market_validation", "opportunity_score": 0-5}}

Keywords should capture the core opportunity (2-5 keywords).
If has_pain_point is false, set pain_type to "", keywords to [], opportunity_score to 0.
opportunity_score: 1=vague frustration, 2=real pain but broad, 3=clear unmet need, 4=specific actionable opportunity, 5=strongest (willing to pay/hiring)."""
```

Update `STAGE1_BATCH_PROMPT` (line 76-89) — add `opportunity_score`:

```python
STAGE1_BATCH_PROMPT = """For each post below, determine whether it contains any product opportunity signal: pain points, unmet needs, demand signals, or market validation.

{posts_text}

Respond ONLY with valid JSON (no markdown, no code blocks). Return one result per post using the post's index number:
{{"results": [
  {{"index": 0, "has_pain_point": true/false, "keywords": ["keyword1", "keyword2"], "pain_type": "pain_point|...|market_validation", "opportunity_score": 0-5}},
  ...
]}}

Rules:
- Include a result for EVERY post index (0 to {max_index})
- Keywords should capture the core opportunity (2-5 keywords)
- If has_pain_point is false, set pain_type to "", keywords to [], opportunity_score to 0
- opportunity_score (1-5): rate the specificity and actionability of the opportunity
  1=vague frustration, 2=real pain but too broad, 3=clear unmet need with context, 4=specific actionable opportunity, 5=strongest signal (willing to pay, hiring for it)"""
```

**Step 6: Implement — Update result parsing**

In `filter_post()` (line 183-192), add opportunity_score parsing:

```python
            return FilterResult(
                has_pain_point=data.get("has_pain_point", False),
                keywords=data.get("keywords", []),
                pain_type=data.get("pain_type", ""),
                source_id=source_id,
                opportunity_score=max(0, min(5, int(data.get("opportunity_score", 0)))),
            )
```

Also update the except block (line 191-192):

```python
        except (json.JSONDecodeError, KeyError):
            return FilterResult(has_pain_point=False, keywords=[], pain_type="", source_id=source_id, opportunity_score=0)
```

In `filter_chunk()` (line 246-252), add opportunity_score:

```python
                    results.append(FilterResult(
                        has_pain_point=item.get("has_pain_point", False),
                        keywords=item.get("keywords", []),
                        pain_type=item.get("pain_type", ""),
                        source_id=post["source_id"],
                        opportunity_score=max(0, min(5, int(item.get("opportunity_score", 0)))),
                    ))
```

In `filter_batch()` (line 315-320), pass score to post dict:

```python
                if result.has_pain_point:
                    post["filter_keywords"] = result.keywords
                    post["pain_type"] = result.pain_type
                    post["opportunity_score"] = result.opportunity_score
                    filtered.append(post)
```

**Step 7: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/analyzers/test_stage1.py -v`
Expected: ALL tests pass (new + existing).

**Step 8: Commit**

```bash
git add backend/src/app/analyzers/stage1_filter.py backend/tests/analyzers/test_stage1.py
git commit -m "feat(stage1): add opportunity_score (1-5) to filter output"
```

---

### Task 2: Stage 2 — Lower HAC threshold + add signal_score + sorted output

**Files:**
- Modify: `backend/src/app/analyzers/stage2_cluster.py:4,17,24-30,243-325`
- Modify: `backend/tests/analyzers/test_stage2.py`

**Step 1: Write the tests**

Update `_make_posts` helper in `backend/tests/analyzers/test_stage2.py` to include engagement and opportunity_score fields:

```python
def _make_posts(n: int) -> list[dict]:
    """Helper to generate n dummy posts with engagement and opportunity_score."""
    return [
        {
            "source_id": str(i),
            "title": f"Post {i}",
            "content": f"Content for post {i}",
            "top_comments": [],
            "filter_keywords": [f"keyword{i}"],
            "source": "reddit",
            "community": "test",
            "pain_type": "pain_point",
            "score": 10 * (i + 1),
            "num_comments": 5 * (i + 1),
            "opportunity_score": min(i + 2, 5),
        }
        for i in range(n)
    ]
```

Add new tests:

```python
@pytest.mark.anyio
async def test_cluster_has_signal_score():
    """Every cluster should have a signal_score computed from its posts."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(3)
    embeddings = _make_embeddings(3)
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        json.dumps({"clusters": []}),
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    for c in clusters:
        assert hasattr(c, "signal_score")
        assert c.signal_score > 0


@pytest.mark.anyio
async def test_clusters_sorted_by_signal_score_descending():
    """Clusters should be returned sorted by signal_score, highest first."""
    mock_llm = AsyncMock()
    mock_embedding = AsyncMock()

    posts = _make_posts(6)
    # Group 0: posts 0,1 (low opportunity_score: 2,3 avg=2.5)
    # Group 1: posts 2,3,4 (high opportunity_score: 4,5,5 avg=4.67)
    # Post 5: single (opportunity_score=5, but only 1 post)
    embeddings = _make_embeddings(6, groups={0: [0, 1], 1: [2, 3, 4]})
    mock_embedding.embed.return_value = embeddings

    mock_llm.analyze.side_effect = [
        json.dumps({"clusters": [
            {"index": 0, "title": "Low score cluster", "summary": "Low"},
            {"index": 1, "title": "High score cluster", "summary": "High"},
        ]}),
        json.dumps({"merge_groups": []}),
    ]

    clusterer = OpportunityClusterer(llm=mock_llm, embedding=mock_embedding)
    clusters = await clusterer.cluster(posts)

    scores = [c.signal_score for c in clusters]
    assert scores == sorted(scores, reverse=True), \
        f"Clusters not sorted by signal_score: {scores}"

    # 3-post cluster should rank above 2-post cluster (more posts + higher avg score)
    assert clusters[0].signal_score > clusters[1].signal_score
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2.py::test_cluster_has_signal_score tests/analyzers/test_stage2.py::test_clusters_sorted_by_signal_score_descending -v`
Expected: FAIL — `signal_score` attribute doesn't exist.

**Step 3: Implement — Update constants and dataclass**

In `backend/src/app/analyzers/stage2_cluster.py`:

Add `import math` at the top (line 4):

```python
import math
```

Change HAC threshold (line 17):

```python
HAC_THRESHOLD = 0.55
```

Update OpportunityCluster dataclass (line 24-30):

```python
@dataclass
class OpportunityCluster:
    title: str
    summary: str
    post_indices: list[int]
    posts: list[dict] = field(default_factory=list)
    pain_type: str = ""
    signal_score: float = 0.0
```

**Step 4: Implement — Add signal score computation**

Add method to `OpportunityClusterer` class (after `_build_embedding_text`):

```python
    @staticmethod
    def _compute_signal_score(cluster: OpportunityCluster) -> float:
        """Compute ranking score from objective data signals.

        Combines three types of signals:
        - Structural: post_count (multiple posts = stronger signal)
        - Semantic: avg opportunity_score from Stage 1 (content quality)
        - Social: engagement metrics, log-dampened to reduce platform bias
        """
        posts = cluster.posts
        post_count = len(posts)

        opp_scores = [p.get("opportunity_score", 0) for p in posts]
        avg_opp = sum(opp_scores) / len(opp_scores) if opp_scores else 0

        total_upvotes = sum(p.get("score", 0) or 0 for p in posts)
        total_comments = sum(p.get("num_comments", 0) or 0 for p in posts)

        return (
            post_count * 10
            + avg_opp * 5
            + math.log1p(total_upvotes)
            + math.log1p(total_comments) * 0.5
        )
```

**Step 5: Implement — Compute scores and sort in cluster()**

At the end of the `cluster()` method, before `return clusters` (after the Stage 2d review/merge block, around line 323-325):

Replace:
```python
        logger.info(f"Stage 2d: Final cluster count after review: {len(clusters)}")

        return clusters
```

With:
```python
        logger.info(f"Stage 2d: Final cluster count after review: {len(clusters)}")

        # Compute signal scores and sort by strength
        for c in clusters:
            c.signal_score = self._compute_signal_score(c)
        clusters.sort(key=lambda c: c.signal_score, reverse=True)

        multi = sum(1 for c in clusters if len(c.posts) > 1)
        logger.info(
            f"Stage 2: Final output — {len(clusters)} clusters "
            f"({multi} multi-post), top signal_score={clusters[0].signal_score:.1f}"
        )

        return clusters
```

**Step 6: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2.py -v`
Expected: ALL tests pass.

**Step 7: Commit**

```bash
git add backend/src/app/analyzers/stage2_cluster.py backend/tests/analyzers/test_stage2.py
git commit -m "feat(stage2): lower HAC threshold 0.62→0.55, add signal_score ranking"
```

---

### Task 3: Config + Pipeline — Add cluster truncation gate

**Files:**
- Modify: `backend/src/app/config.py:48`
- Modify: `backend/src/app/services/pipeline.py:340-363`

**Step 1: Add config**

In `backend/src/app/config.py`, after the embedding settings (after line 48):

```python
    # Pipeline clustering gate
    max_analysis_clusters: int = 30
```

**Step 2: Implement — Truncate in run_shared_stages**

In `backend/src/app/services/pipeline.py`, in `run_shared_stages()`, after `clusters = await self.clusterer.cluster(filtered_posts)` (line 342), add the gate:

```python
        clusters = await self.clusterer.cluster(filtered_posts)

        # Cluster gate: only pass top-N clusters (by signal_score) to deep analysis
        from app.config import settings
        total_clusters = len(clusters)
        if total_clusters > settings.max_analysis_clusters:
            clusters = clusters[:settings.max_analysis_clusters]
            logger.info(
                f"Stage 2 gate: {total_clusters} → {len(clusters)} clusters "
                f"(cutoff signal_score={clusters[-1].signal_score:.1f})"
            )

        logger.info(
            f"Stage 2: {len(filtered_posts)} posts grouped into {len(clusters)} clusters"
            + (f" (gated from {total_clusters})" if total_clusters > len(clusters) else "")
        )
```

**Step 3: Run existing tests**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests pass.

**Step 4: Commit**

```bash
git add backend/src/app/config.py backend/src/app/services/pipeline.py
git commit -m "feat(pipeline): add cluster gate — truncate to top-N by signal_score"
```

---

### Task 4: Pipeline — Skip evidence extraction for single-post clusters

Single-post clusters have completion/prompt ratio of 5.9x in evidence extraction — the LLM is paraphrasing, not extracting. Use post content directly instead.

**Files:**
- Modify: `backend/src/app/analyzers/stage3_evidence.py:67-80`
- Modify: `backend/src/app/services/pipeline.py:452-459`

**Step 1: Add pass-through evidence function**

In `backend/src/app/analyzers/stage3_evidence.py`, add after `_empty_evidence()` (after line 80):

```python
def evidence_from_single_post(post: dict) -> dict:
    """Create minimal evidence from a single post without LLM extraction.

    For single-post clusters, LLM extraction just paraphrases the content
    (completion/prompt ratio ~6x). This function passes through the post
    content directly in the expected evidence format.
    """
    title = post.get("title", "")
    content = post.get("content", "")
    url = post.get("url", "")
    pain_type = post.get("pain_type", "")

    result = _empty_evidence()

    if title:
        result["pain_points"] = [{
            "description": title,
            "severity": "unknown",
            "affected_users": "",
            "source_posts": [0],
        }]

    if content:
        result["user_quotes"] = [{
            "quote": content[:500],
            "source_index": 0,
            "context": f"Original post on {post.get('source', 'unknown')}",
        }]

    if url:
        result["urls_shared"] = [{"url": url, "context": title, "post_index": 0}]

    if pain_type == "willingness_to_pay":
        result["pay_signals"] = [title]
    elif pain_type == "workaround":
        result["workarounds"] = [content[:300] if content else title]
    elif pain_type == "solution_request":
        result["solution_requests"] = [title]

    return result
```

**Step 2: Write the test**

Add to `backend/tests/analyzers/test_stage3_evidence.py` (create if it doesn't exist):

```python
from app.analyzers.stage3_evidence import evidence_from_single_post, _empty_evidence


def test_evidence_from_single_post_basic():
    post = {
        "title": "Need tool for X",
        "content": "I manually do X every week and it takes hours",
        "url": "https://reddit.com/r/test/123",
        "source": "reddit",
        "pain_type": "pain_point",
    }
    result = evidence_from_single_post(post)

    assert len(result["pain_points"]) == 1
    assert result["pain_points"][0]["description"] == "Need tool for X"
    assert len(result["user_quotes"]) == 1
    assert "manually do X" in result["user_quotes"][0]["quote"]
    assert len(result["urls_shared"]) == 1
    # All 10 keys present
    assert set(result.keys()) == set(_empty_evidence().keys())


def test_evidence_from_single_post_pay_signal():
    post = {
        "title": "Budget $5k for automation tool",
        "content": "Looking for someone to build...",
        "url": "",
        "source": "freelancer",
        "pain_type": "willingness_to_pay",
    }
    result = evidence_from_single_post(post)
    assert len(result["pay_signals"]) == 1


def test_evidence_from_single_post_empty():
    post = {"title": "", "content": "", "url": "", "source": "", "pain_type": ""}
    result = evidence_from_single_post(post)
    assert set(result.keys()) == set(_empty_evidence().keys())
    assert result["pain_points"] == []
```

**Step 3: Run test**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3_evidence.py -v`
Expected: PASS.

**Step 4: Implement — Update pipeline evidence extraction**

In `backend/src/app/services/pipeline.py`, add import near the top (with other stage3 imports):

```python
from app.analyzers.stage3_evidence import evidence_from_single_post
```

Replace the evidence extraction block (around lines 452-459):

```python
            # ── Step 1: Evidence Extraction ──────────────────────────
            async def _step1_progress(current, total):
                await _progress("analyzing", "Extracting evidence from posts", current, total)

            evidence_results = await self.evidence_extractor.extract_all(
                shared_result.clusters, on_progress=_step1_progress,
            )
            logger.info(f"Step 1: Evidence extracted for {len(evidence_results)} clusters")
```

With:

```python
            # ── Step 1: Evidence Extraction ──────────────────────────
            # Single-post clusters: use post content directly (skip LLM)
            # Multi-post clusters: LLM extraction to aggregate across posts
            async def _step1_progress(current, total):
                await _progress("analyzing", "Extracting evidence from posts", current, total)

            multi_clusters = []
            multi_indices = []
            evidence_results: list[dict] = [{}] * len(shared_result.clusters)

            for i, cluster in enumerate(shared_result.clusters):
                if len(cluster.posts) == 1:
                    evidence_results[i] = evidence_from_single_post(cluster.posts[0])
                else:
                    multi_clusters.append(cluster)
                    multi_indices.append(i)

            if multi_clusters:
                multi_evidence = await self.evidence_extractor.extract_all(
                    multi_clusters, on_progress=_step1_progress,
                )
                for j, idx in enumerate(multi_indices):
                    evidence_results[idx] = multi_evidence[j]
            else:
                if _step1_progress:
                    await _step1_progress(len(shared_result.clusters), len(shared_result.clusters))

            logger.info(
                f"Step 1: Evidence — {len(multi_clusters)} via LLM, "
                f"{len(shared_result.clusters) - len(multi_clusters)} pass-through"
            )
```

**Step 5: Run existing tests**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests pass.

**Step 6: Commit**

```bash
git add backend/src/app/analyzers/stage3_evidence.py backend/tests/analyzers/test_stage3_evidence.py backend/src/app/services/pipeline.py
git commit -m "feat(pipeline): skip evidence extraction for single-post clusters"
```

---

### Task 5: Pipeline — Replace quick_score with signal_score for research tiering

The current pipeline runs `quick_score()` on every cluster (one LLM call each) just to determine which 5 get deep web-search research. After the cluster gate, `signal_score` already captures content quality + engagement. Combined with prematch score, it's sufficient for tiering.

**Files:**
- Modify: `backend/src/app/services/pipeline.py:462-477`

**Step 1: Replace quick_score loop**

In `backend/src/app/services/pipeline.py`, replace the quick_score block (lines 462-477):

```python
            # ── Compute research priorities and tiers ────────────────
            quick_scores = []
            for cluster in shared_result.clusters:
                try:
                    qs = await self.deep_analyzer.quick_score(cluster)
                except Exception:
                    qs = min(len(cluster.posts) * 10, 50)
                quick_scores.append(qs)

            research_priorities = []
            for i, cluster in enumerate(shared_result.clusters):
                qs = quick_scores[i]
                ms = prematch_results[i].match_score * 10 if prematch_results and i < len(prematch_results) else 50
                priority = qs * 0.5 + ms * 0.5
                research_priorities.append((i, priority))
            research_priorities.sort(key=lambda x: x[1], reverse=True)
            deep_indices = {idx for idx, _ in research_priorities[:5]}
```

With:

```python
            # ── Compute research tiers using signal_score + prematch ──
            # signal_score already captures content quality + engagement (from Stage 2)
            # prematch match_score captures user relevance (from Stage 2.7)
            # No additional LLM calls needed (previously: N quick_score calls)
            research_priorities = []
            for i, cluster in enumerate(shared_result.clusters):
                ss = cluster.signal_score
                ms = prematch_results[i].match_score * 10 if prematch_results and i < len(prematch_results) else 50
                priority = ss * 0.3 + ms * 0.7
                research_priorities.append((i, priority))
            research_priorities.sort(key=lambda x: x[1], reverse=True)
            deep_indices = {idx for idx, _ in research_priorities[:5]}
```

**Step 2: Run existing tests**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests pass.

**Step 3: Commit**

```bash
git add backend/src/app/services/pipeline.py
git commit -m "feat(pipeline): replace quick_score LLM calls with signal_score-based tiering"
```

---

### Task 6: Full integration verification

**Step 1: Verify all imports work**

```bash
cd backend && python -c "
from app.analyzers.stage1_filter import RoughFilter, FilterResult
from app.analyzers.stage2_cluster import OpportunityClusterer, OpportunityCluster
from app.analyzers.stage3_evidence import evidence_from_single_post, _empty_evidence
from app.config import settings
print(f'FilterResult fields: {[f.name for f in FilterResult.__dataclass_fields__.values()]}')
print(f'OpportunityCluster fields: {[f.name for f in OpportunityCluster.__dataclass_fields__.values()]}')
print(f'max_analysis_clusters: {settings.max_analysis_clusters}')
print(f'HAC threshold: 0.55')
print('All imports OK')
"
```

Expected:
```
FilterResult fields: ['has_pain_point', 'keywords', 'pain_type', 'source_id', 'opportunity_score']
OpportunityCluster fields: ['title', 'summary', 'post_indices', 'posts', 'pain_type', 'signal_score']
max_analysis_clusters: 30
HAC threshold: 0.55
All imports OK
```

**Step 2: Run full test suite**

Run: `cd backend && python -m pytest tests/ -v --timeout=30`
Expected: All tests pass.

**Step 3: Final commit if any fixes needed**

```bash
git add -A
git commit -m "fix: integration fixes for cluster gate optimization"
```

---

## Summary of Changes

| Change | File | Impact |
|--------|------|--------|
| Stage 1 adds `opportunity_score` (1-5) | `stage1_filter.py` | Near-zero cost — piggybacks on existing LLM call |
| HAC threshold 0.62→0.55 | `stage2_cluster.py` | Better grouping — fewer single-post clusters |
| `signal_score` computation + sorting | `stage2_cluster.py` | Quality-ranked clusters — no LLM cost |
| Cluster gate (top-30) | `pipeline.py`, `config.py` | 254→30 clusters — 8x reduction in downstream LLM calls |
| Single-post evidence skip | `stage3_evidence.py`, `pipeline.py` | Eliminates ~90% of evidence extraction LLM calls |
| Remove quick_score | `pipeline.py` | Eliminates ~30 LLM calls (previously ~254) |

## Projected Impact

| Metric | Before | After | Reduction |
|--------|--------|-------|-----------|
| Clusters entering Stage 3 | 254 | ≤30 | 8x |
| Evidence extraction calls | 254 | ~5-10 (multi-post only) | 25-50x |
| quick_score calls | 254 | 0 | eliminated |
| Research calls | 254 | ≤30 | 8x |
| Synthesis calls | 254 | ≤30 | 8x |
| Estimated total time | ~130 min | <15 min | 8-10x |
| Estimated total cost | ~¥3.00 | <¥0.50 | 6x |
