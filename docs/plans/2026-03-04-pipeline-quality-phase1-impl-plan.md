# Pipeline Quality Phase 1 — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement three credibility and foundational intelligence improvements to the analysis pipeline: data-driven market signals, user voice citation verification, and historical opportunity matching.

**Architecture:** Three independent features that modify `pipeline.py` post-processing, add a new Stage 2.5 matching step, and enhance the Stage 3 prompt. All changes are additive — existing pipeline stages are not altered. One Alembic migration covers all model changes.

**Tech Stack:** Python (FastAPI, SQLAlchemy async, Alembic), TypeScript (React, Tailwind, shadcn/ui), LLM calls via `LLMProvider.analyze()`.

---

## Task 1: Add `data_signals` JSONB Column to Opportunity Model

**Files:**
- Modify: `backend/src/app/models/opportunity.py:89` (add column at end)

**Step 1: Add the column**

Add after line 88 (`created_at` column), before the closing of the class:

```python
    data_signals: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
```

**Step 2: Verify the model imports**

Ensure `JSONB` is already imported (it should be — `user_voices`, `demand_evidence`, etc. already use it).

**Step 3: Commit**

```bash
git add backend/src/app/models/opportunity.py
git commit -m "feat: add data_signals JSONB column to Opportunity model"
```

---

## Task 2: Create Alembic Migration for `data_signals`

**Files:**
- Create: `backend/alembic/versions/<auto>_add_data_signals.py` (auto-generated)

**Step 1: Check current Alembic head**

Run: `cd backend && alembic heads`

**Step 2: Generate migration**

Run: `cd backend && alembic revision --autogenerate -m "add data_signals to opportunities"`

**Step 3: Review the generated migration**

Open the generated file and verify it contains:
```python
op.add_column('opportunities', sa.Column('data_signals', postgresql.JSONB(), nullable=True))
```

And the downgrade has:
```python
op.drop_column('opportunities', 'data_signals')
```

**Step 4: Apply migration**

Run: `cd backend && alembic upgrade head`

**Step 5: Commit**

```bash
git add backend/alembic/versions/
git commit -m "migration: add data_signals column to opportunities"
```

---

## Task 3: Write Tests for `_compute_data_signals()`

**Files:**
- Modify: `backend/tests/services/test_pipeline.py`

**Step 1: Write the test**

Add at the end of the test file:

```python
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock
from app.analyzers.stage2_cluster import OpportunityCluster


class TestComputeDataSignals:
    """Tests for _compute_data_signals() method."""

    def _make_pipeline(self):
        """Create a minimal pipeline instance for testing."""
        return _make_pipeline()

    def _make_cluster_with_posts(self, posts: list[dict]) -> OpportunityCluster:
        return OpportunityCluster(
            title="Test Cluster",
            summary="Test summary",
            post_indices=list(range(len(posts))),
            posts=posts,
            pain_type="pain_point",
        )

    def test_basic_data_signals(self):
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_posts([
            {"source": "reddit", "score": 100, "num_comments": 20, "pain_type": "pain_point",
             "posted_at": datetime.now(timezone.utc).isoformat()},
            {"source": "hn", "score": 50, "num_comments": 10, "pain_type": "willingness_to_pay",
             "posted_at": datetime.now(timezone.utc).isoformat()},
            {"source": "reddit", "score": 200, "num_comments": 30, "pain_type": "pain_point",
             "posted_at": datetime.now(timezone.utc).isoformat()},
        ])
        signals = pipeline._compute_data_signals(cluster)
        assert signals["post_count"] == 3
        assert signals["total_upvotes"] == 350
        assert signals["total_comments"] == 60
        assert signals["platform_count"] == 2
        assert signals["platforms"] == {"reddit": 2, "hn": 1}
        assert signals["has_willingness_to_pay"] is True
        assert signals["pay_signal_count"] == 1
        assert signals["max_single_post_score"] == 200

    def test_data_signals_no_pay_signals(self):
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_posts([
            {"source": "reddit", "score": 10, "num_comments": 5, "pain_type": "pain_point"},
        ])
        signals = pipeline._compute_data_signals(cluster)
        assert signals["has_willingness_to_pay"] is False
        assert signals["pay_signal_count"] == 0

    def test_data_signals_missing_fields(self):
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_posts([
            {"source": "v2ex"},  # no score, no num_comments, no pain_type
        ])
        signals = pipeline._compute_data_signals(cluster)
        assert signals["post_count"] == 1
        assert signals["total_upvotes"] == 0
        assert signals["total_comments"] == 0
        assert signals["max_single_post_score"] == 0

    def test_data_signals_avg_post_age(self):
        pipeline = self._make_pipeline()
        two_days_ago = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        cluster = self._make_cluster_with_posts([
            {"source": "reddit", "score": 10, "num_comments": 5,
             "posted_at": two_days_ago},
        ])
        signals = pipeline._compute_data_signals(cluster)
        assert signals["avg_post_age_days"] is not None
        assert signals["avg_post_age_days"] >= 1.5  # roughly 2 days
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py::TestComputeDataSignals -v`
Expected: FAIL — `_compute_data_signals` not found on pipeline

**Step 3: Commit test**

```bash
git add backend/tests/services/test_pipeline.py
git commit -m "test: add tests for _compute_data_signals"
```

---

## Task 4: Implement `_compute_data_signals()` in Pipeline

**Files:**
- Modify: `backend/src/app/services/pipeline.py`

**Step 1: Add the method to `AnalysisPipeline` class**

Add after `_build_fact_profile()` (after line ~454):

```python
    def _compute_data_signals(self, cluster) -> dict:
        """Compute real engagement data from cluster's raw posts."""
        posts = cluster.posts
        total_upvotes = sum(p.get("score", 0) or 0 for p in posts)
        total_comments = sum(p.get("num_comments", 0) or 0 for p in posts)

        platforms: dict[str, int] = {}
        pay_signal_count = 0
        scores: list[int] = []
        ages: list[float] = []
        now = datetime.now(timezone.utc)

        for p in posts:
            src = p.get("source", "unknown")
            platforms[src] = platforms.get(src, 0) + 1
            if p.get("pain_type") == "willingness_to_pay":
                pay_signal_count += 1
            score = p.get("score", 0) or 0
            if score:
                scores.append(score)
            posted_at = p.get("posted_at")
            if posted_at:
                if isinstance(posted_at, str):
                    try:
                        posted_at = datetime.fromisoformat(posted_at)
                    except (ValueError, TypeError):
                        posted_at = None
                if posted_at:
                    if posted_at.tzinfo is None:
                        posted_at = posted_at.replace(tzinfo=timezone.utc)
                    ages.append((now - posted_at).total_seconds() / 86400)

        return {
            "post_count": len(posts),
            "total_upvotes": total_upvotes,
            "total_comments": total_comments,
            "platform_count": len(platforms),
            "platforms": platforms,
            "avg_post_age_days": round(sum(ages) / len(ages), 1) if ages else None,
            "has_willingness_to_pay": pay_signal_count > 0,
            "pay_signal_count": pay_signal_count,
            "max_single_post_score": max(scores) if scores else 0,
        }
```

**Step 2: Call it in `run_for_user()` post-processing loop**

In `run_for_user()`, inside the `for opp, cluster in zip(...)` loop (around line ~340), add after the existing `cross_platform_count` assignment:

```python
            opp["data_signals"] = self._compute_data_signals(cluster)
```

**Step 3: Ensure import**

Add `timezone` to the datetime import at top of file if not present:
```python
from datetime import datetime, timezone
```

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py::TestComputeDataSignals -v`
Expected: PASS

**Step 5: Run full pipeline tests**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py -v`
Expected: All PASS (existing tests should not break)

**Step 6: Commit**

```bash
git add backend/src/app/services/pipeline.py
git commit -m "feat: compute data_signals from cluster post engagement data"
```

---

## Task 5: Write Tests for User Voice Verification

**Files:**
- Modify: `backend/tests/services/test_pipeline.py`

**Step 1: Write the tests**

Add to the test file:

```python
class TestVerifyUserVoices:
    """Tests for _verify_user_voices() method."""

    def _make_pipeline(self):
        return _make_pipeline()

    def _make_cluster_with_content(self, posts: list[dict]) -> OpportunityCluster:
        return OpportunityCluster(
            title="Test",
            summary="Test",
            post_indices=list(range(len(posts))),
            posts=posts,
            pain_type="pain_point",
        )

    def test_verified_when_quote_in_content(self):
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_content([
            {"content": "I've been searching for a good auth library for months",
             "top_comments": [], "url": "https://reddit.com/r/test/1"},
        ])
        opp = {
            "user_voices": [
                {"quote": "searching for a good auth library", "source_index": 0, "context": ""}
            ]
        }
        result = pipeline._verify_user_voices(opp, cluster)
        assert result["user_voices"][0]["verified"] is True

    def test_not_verified_when_fabricated(self):
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_content([
            {"content": "I need a better database tool",
             "top_comments": [], "url": "https://reddit.com/r/test/1"},
        ])
        opp = {
            "user_voices": [
                {"quote": "This is the best product I have ever used in my entire career",
                 "source_index": 0, "context": ""}
            ]
        }
        result = pipeline._verify_user_voices(opp, cluster)
        assert result["user_voices"][0]["verified"] is False

    def test_verified_in_comments(self):
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_content([
            {"content": "Title text",
             "top_comments": ["I would pay for a solution to this problem"],
             "url": "https://reddit.com/r/test/1"},
        ])
        opp = {
            "user_voices": [
                {"quote": "pay for a solution to this problem", "source_index": 0, "context": ""}
            ]
        }
        result = pipeline._verify_user_voices(opp, cluster)
        assert result["user_voices"][0]["verified"] is True

    def test_source_url_injected_from_post(self):
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_content([
            {"content": "I need a tool for this",
             "top_comments": [], "url": "https://reddit.com/r/test/1"},
            {"content": "Same here, would love a solution",
             "top_comments": [], "url": "https://news.ycombinator.com/item?id=2"},
        ])
        opp = {
            "user_voices": [
                {"quote": "would love a solution", "source_index": 1, "context": ""}
            ]
        }
        result = pipeline._verify_user_voices(opp, cluster)
        assert result["user_voices"][0]["source_url"] == "https://news.ycombinator.com/item?id=2"

    def test_handles_string_voices_gracefully(self):
        """Legacy format: user_voices might be plain strings."""
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_content([
            {"content": "Some content here", "top_comments": []},
        ])
        opp = {"user_voices": ["Some content here"]}
        result = pipeline._verify_user_voices(opp, cluster)
        assert result["user_voices"][0]["quote"] == "Some content here"
        assert result["user_voices"][0]["verified"] is True

    def test_empty_voices_returns_unchanged(self):
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_content([
            {"content": "test", "top_comments": []},
        ])
        opp = {"user_voices": []}
        result = pipeline._verify_user_voices(opp, cluster)
        assert result["user_voices"] == []

    def test_none_voices_returns_unchanged(self):
        pipeline = self._make_pipeline()
        cluster = self._make_cluster_with_content([
            {"content": "test", "top_comments": []},
        ])
        opp = {"user_voices": None}
        result = pipeline._verify_user_voices(opp, cluster)
        assert result.get("user_voices") is None
```

**Step 2: Run to verify failure**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py::TestVerifyUserVoices -v`
Expected: FAIL — `_verify_user_voices` not found

**Step 3: Commit**

```bash
git add backend/tests/services/test_pipeline.py
git commit -m "test: add tests for user voice citation verification"
```

---

## Task 6: Implement User Voice Verification in Pipeline

**Files:**
- Modify: `backend/src/app/services/pipeline.py`

**Step 1: Add `_verify_user_voices()` method**

Add after `_compute_data_signals()`:

```python
    def _verify_user_voices(self, opp: dict, cluster) -> dict:
        """Verify user_voices quotes against actual post content in the cluster."""
        voices = opp.get("user_voices")
        if not voices or not isinstance(voices, list):
            return opp

        # Build searchable corpus from all posts in the cluster
        corpus_parts: list[str] = []
        for post in cluster.posts:
            content = post.get("content", "")
            if content:
                corpus_parts.append(content)
            comments = post.get("top_comments", [])
            if isinstance(comments, list):
                for c in comments:
                    if isinstance(c, str):
                        corpus_parts.append(c)
                    elif isinstance(c, dict):
                        corpus_parts.append(c.get("body", c.get("text", "")))
        full_corpus = " ".join(corpus_parts).lower()

        verified_voices: list[dict] = []
        for voice in voices:
            # Handle legacy string format
            if isinstance(voice, str):
                voice = {"quote": voice, "source_index": None, "context": ""}

            quote = voice.get("quote", "")
            if not quote:
                continue

            quote_lower = quote.lower().strip()
            if len(quote_lower) < 10:
                voice["verified"] = False
            elif quote_lower in full_corpus:
                voice["verified"] = True
            else:
                # Fuzzy: check if ≥60% of words appear in corpus
                words = quote_lower.split()
                matched = sum(1 for w in words if w in full_corpus)
                voice["verified"] = (matched / len(words)) >= 0.6 if words else False

            # Inject source URL from the referenced post
            source_idx = voice.get("source_index")
            if source_idx is not None and isinstance(source_idx, int):
                if 0 <= source_idx < len(cluster.posts):
                    voice["source_url"] = cluster.posts[source_idx].get("url", "")

            verified_voices.append(voice)

        opp["user_voices"] = verified_voices
        return opp
```

**Step 2: Call it in `run_for_user()` post-processing loop**

In the `for opp, cluster in zip(...)` loop, add after the `data_signals` line:

```python
            self._verify_user_voices(opp, cluster)
```

**Step 3: Run tests**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py::TestVerifyUserVoices -v`
Expected: All PASS

**Step 4: Run full pipeline tests**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py -v`
Expected: All PASS

**Step 5: Commit**

```bash
git add backend/src/app/services/pipeline.py
git commit -m "feat: verify user voice citations against source post content"
```

---

## Task 7: Update Stage 3 Prompt for Citation Enforcement

**Files:**
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py`

**Step 1: Locate the `user_voices` line in the prompt**

In `STAGE3_PROMPT` (around line 62), find the current `user_voices` definition:
```
"user_voices": [{"quote": "...", "source_url": "...", "context": "..."}],
```

**Step 2: Update to require source_index**

Replace with:
```
"user_voices": [{"quote": "exact quote from posts above", "source_index": 0, "context": "brief context"}],
```

**Step 3: Add citation enforcement instruction**

Find the scoring guide section near the end of the prompt (around line 115). Add immediately before the scoring guide:

```
CRITICAL RULES:
- Each user_voice MUST be a DIRECT QUOTE copied from the posts or comments above. Include the post number as source_index (0-based). Do NOT paraphrase, rephrase, or fabricate any quotes.
- Competitor user_complaints must also come from the actual posts. Do not invent complaints.
```

**Step 4: Run Stage 3 tests**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3.py -v`
Expected: All PASS (prompt changes don't break tests since tests mock LLM responses)

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage3_deep_analysis.py
git commit -m "feat: enforce direct citation in Stage 3 user_voices prompt"
```

---

## Task 8: Write Tests for Historical Opportunity Matching

**Files:**
- Create: `backend/tests/services/test_historical_matching.py`

**Step 1: Write the tests**

```python
"""Tests for historical opportunity matching (Stage 2.5)."""
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.analyzers.stage2_cluster import OpportunityCluster


def _make_cluster(title: str, posts: list[dict] | None = None) -> OpportunityCluster:
    if posts is None:
        posts = [{"title": title, "content": "test", "source": "reddit"}]
    return OpportunityCluster(
        title=title,
        summary=f"Summary of {title}",
        post_indices=[0],
        posts=posts,
        pain_type="pain_point",
    )


def _make_pipeline():
    """Create pipeline with mocked dependencies."""
    from tests.services.test_pipeline import _make_pipeline
    return _make_pipeline()


class TestMatchHistoricalOpportunities:
    @pytest.mark.asyncio
    async def test_no_historical_returns_empty(self):
        pipeline = _make_pipeline()
        pipeline.opportunity_repo.get_recent_titles = AsyncMock(return_value=[])
        user_id = uuid.uuid4()
        result = await pipeline._match_historical_opportunities(
            [_make_cluster("Auth library frustration")], user_id
        )
        assert result == {}

    @pytest.mark.asyncio
    async def test_matches_returned_correctly(self):
        pipeline = _make_pipeline()
        opp_id = str(uuid.uuid4())
        pipeline.opportunity_repo.get_recent_titles = AsyncMock(return_value=[
            {"id": opp_id, "title": "Node.js auth issues", "one_liner": "test",
             "occurrence_count": 2, "last_seen_at": "2026-03-03"},
        ])
        # Mock LLM to return a match
        pipeline.deep_analyzer.llm.analyze = AsyncMock(
            return_value='{"matches": {"1": "' + opp_id + '"}}'
        )
        result = await pipeline._match_historical_opportunities(
            [_make_cluster("Authentication library pain points")], uuid.uuid4()
        )
        assert 0 in result
        assert result[0]["id"] == opp_id
        assert result[0]["occurrence_count"] == 2

    @pytest.mark.asyncio
    async def test_no_match_returns_null(self):
        pipeline = _make_pipeline()
        pipeline.opportunity_repo.get_recent_titles = AsyncMock(return_value=[
            {"id": str(uuid.uuid4()), "title": "Unrelated topic", "one_liner": "",
             "occurrence_count": 1, "last_seen_at": None},
        ])
        pipeline.deep_analyzer.llm.analyze = AsyncMock(
            return_value='{"matches": {"1": null}}'
        )
        result = await pipeline._match_historical_opportunities(
            [_make_cluster("Something completely different")], uuid.uuid4()
        )
        assert result == {}

    @pytest.mark.asyncio
    async def test_malformed_json_returns_empty(self):
        pipeline = _make_pipeline()
        pipeline.opportunity_repo.get_recent_titles = AsyncMock(return_value=[
            {"id": str(uuid.uuid4()), "title": "Some opp", "one_liner": "",
             "occurrence_count": 1, "last_seen_at": None},
        ])
        pipeline.deep_analyzer.llm.analyze = AsyncMock(
            return_value="I cannot process this request"
        )
        result = await pipeline._match_historical_opportunities(
            [_make_cluster("Test cluster")], uuid.uuid4()
        )
        assert result == {}

    @pytest.mark.asyncio
    async def test_multiple_clusters_some_match(self):
        pipeline = _make_pipeline()
        opp_id_a = str(uuid.uuid4())
        pipeline.opportunity_repo.get_recent_titles = AsyncMock(return_value=[
            {"id": opp_id_a, "title": "Auth problems", "one_liner": "",
             "occurrence_count": 1, "last_seen_at": None},
        ])
        pipeline.deep_analyzer.llm.analyze = AsyncMock(
            return_value='{"matches": {"1": "' + opp_id_a + '", "2": null, "3": null}}'
        )
        clusters = [
            _make_cluster("Authentication issues"),
            _make_cluster("Database performance"),
            _make_cluster("CI/CD pipeline tools"),
        ]
        result = await pipeline._match_historical_opportunities(clusters, uuid.uuid4())
        assert 0 in result
        assert 1 not in result
        assert 2 not in result

    @pytest.mark.asyncio
    async def test_uses_fast_model(self):
        pipeline = _make_pipeline()
        pipeline.opportunity_repo.get_recent_titles = AsyncMock(return_value=[
            {"id": str(uuid.uuid4()), "title": "Test", "one_liner": "",
             "occurrence_count": 1, "last_seen_at": None},
        ])
        pipeline.deep_analyzer.llm.analyze = AsyncMock(return_value='{"matches": {"1": null}}')
        await pipeline._match_historical_opportunities(
            [_make_cluster("Test")], uuid.uuid4()
        )
        call_args = pipeline.deep_analyzer.llm.analyze.call_args
        assert call_args.kwargs.get("model") == "fast" or call_args[1].get("model") == "fast"
```

**Step 2: Run to verify failure**

Run: `cd backend && python -m pytest tests/services/test_historical_matching.py -v`
Expected: FAIL — `_match_historical_opportunities` not found

**Step 3: Commit**

```bash
git add backend/tests/services/test_historical_matching.py
git commit -m "test: add tests for historical opportunity matching (Stage 2.5)"
```

---

## Task 9: Add `get_recent_titles()` to OpportunityRepo

**Files:**
- Modify: `backend/src/app/repos/opportunity_repo.py`

**Step 1: Add the method**

Add after `list_starred()` (end of file):

```python
    async def get_recent_titles(
        self, user_id: uuid.UUID, days: int = 30
    ) -> list[dict]:
        """Get recent opportunity titles for historical matching."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        stmt = (
            select(
                Opportunity.id,
                Opportunity.title,
                Opportunity.one_liner,
                Opportunity.occurrence_count,
                Opportunity.last_seen_at,
                Opportunity.first_seen_at,
            )
            .where(
                Opportunity.user_id == user_id,
                Opportunity.created_at >= cutoff,
            )
            .order_by(Opportunity.last_seen_at.desc().nullslast())
            .limit(200)
        )
        result = await self.session.execute(stmt)
        return [
            {
                "id": str(row.id),
                "title": row.title,
                "one_liner": row.one_liner or "",
                "occurrence_count": row.occurrence_count or 1,
                "last_seen_at": str(row.last_seen_at) if row.last_seen_at else None,
                "first_seen_at": str(row.first_seen_at) if row.first_seen_at else None,
            }
            for row in result.all()
        ]

    async def update_occurrence(
        self, opp_id: uuid.UUID, occurrence_count: int, last_seen_at
    ) -> None:
        """Update occurrence tracking fields on a matched opportunity."""
        stmt = (
            update(Opportunity)
            .where(Opportunity.id == opp_id)
            .values(
                occurrence_count=occurrence_count,
                last_seen_at=last_seen_at,
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()
```

**Step 2: Add missing imports at top of file**

Ensure these are imported:
```python
from datetime import datetime, timezone, timedelta
from sqlalchemy import update
```

**Step 3: Commit**

```bash
git add backend/src/app/repos/opportunity_repo.py
git commit -m "feat: add get_recent_titles and update_occurrence to OpportunityRepo"
```

---

## Task 10: Implement Historical Matching in Pipeline

**Files:**
- Modify: `backend/src/app/services/pipeline.py`

**Step 1: Add `_match_historical_opportunities()` method**

Add after `_verify_user_voices()`:

```python
    @observe(name="historical-matching")
    async def _match_historical_opportunities(
        self, clusters: list, user_id: uuid.UUID
    ) -> dict[int, dict]:
        """Match today's clusters against historical opportunities using fast LLM.

        Returns dict mapping cluster index (0-based) to matched historical opportunity info.
        """
        historical = await self.opportunity_repo.get_recent_titles(user_id, days=30)
        if not historical:
            return {}

        # Build prompt
        cluster_lines = "\n".join(
            f'{i + 1}. "{c.title}"' for i, c in enumerate(clusters)
        )
        hist_lines = "\n".join(
            f'{h["id"]}. "{h["title"]}" (seen {h["occurrence_count"]} time(s))'
            for h in historical
        )

        prompt = f"""You are matching today's opportunity clusters with historical opportunities.
Two items match if they describe the SAME underlying user pain point or product opportunity, even if worded differently.

Today's clusters:
{cluster_lines}

Historical opportunities (past 30 days):
{hist_lines}

Return JSON: {{"matches": {{"1": "historical_id_or_null", "2": "historical_id_or_null", ...}}}}
Include an entry for every cluster number. Use the exact historical opportunity ID (UUID) as the value, or null if no match.
Only match if you are confident they describe the same problem. When in doubt, return null."""

        try:
            response = await self.deep_analyzer.llm.analyze(
                prompt, model="fast",
                system_prompt="You are a matching engine. Return only valid JSON."
            )
            data = extract_json(response)
        except Exception:
            logger.warning("Historical matching LLM call failed, skipping")
            return {}

        if not data or "matches" not in data:
            return {}

        # Build lookup for historical opportunities by ID
        hist_by_id = {h["id"]: h for h in historical}

        matches: dict[int, dict] = {}
        for cluster_idx_str, opp_id in data["matches"].items():
            if not opp_id or opp_id == "null":
                continue
            try:
                cluster_idx = int(cluster_idx_str) - 1  # prompt uses 1-based
            except (ValueError, TypeError):
                continue
            if opp_id in hist_by_id and 0 <= cluster_idx < len(clusters):
                matches[cluster_idx] = hist_by_id[opp_id]

        return matches
```

**Step 2: Ensure `extract_json` import**

At top of file, verify `extract_json` is imported:
```python
from app.llm.json_utils import extract_json
```

If `json_utils.py` source is missing (only `.pyc` exists), create the import from whatever path the other stages use. Check `stage3_deep_analysis.py` for the correct import path.

**Step 3: Call matching in `run_for_user()` before Stage 3**

In `run_for_user()`, find where Stage 3 is called (around line 324). Add BEFORE the Stage 3 call:

```python
        # Stage 2.5: Historical opportunity matching
        if progress_callback:
            await progress_callback("analyzing", "Matching historical opportunities...", 0, 0)
        historical_matches = await self._match_historical_opportunities(
            shared_result.clusters, user_id
        )
```

**Step 4: Update post-processing to use matches**

In the `for opp, cluster in zip(...)` loop, replace the hardcoded occurrence/trend lines:

```python
        for i, (opp, cluster) in enumerate(zip(opportunity_dicts, shared_result.clusters)):
```

Then replace:
```python
            opp["first_seen_at"] = now
            opp["last_seen_at"] = now
            opp["occurrence_count"] = 1
            opp["trend_direction"] = "new"
```

With:
```python
            match = historical_matches.get(i)
            if match:
                opp["occurrence_count"] = match["occurrence_count"] + 1
                opp["first_seen_at"] = match.get("first_seen_at") or now
                opp["last_seen_at"] = now
                # Compute trend direction based on occurrence count
                if opp["occurrence_count"] >= 4:
                    opp["trend_direction"] = "rising"
                elif opp["occurrence_count"] >= 2:
                    opp["trend_direction"] = "stable"
                else:
                    opp["trend_direction"] = "new"
                # Update the historical opportunity record
                try:
                    await self.opportunity_repo.update_occurrence(
                        uuid.UUID(match["id"]),
                        occurrence_count=opp["occurrence_count"],
                        last_seen_at=now,
                    )
                except Exception:
                    logger.warning(f"Failed to update historical opp {match['id']}")
            else:
                opp["first_seen_at"] = now
                opp["last_seen_at"] = now
                opp["occurrence_count"] = 1
                opp["trend_direction"] = "new"
```

**Step 5: Run matching tests**

Run: `cd backend && python -m pytest tests/services/test_historical_matching.py -v`
Expected: All PASS

**Step 6: Run full pipeline tests**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py -v`
Expected: All PASS

**Step 7: Commit**

```bash
git add backend/src/app/services/pipeline.py
git commit -m "feat: implement historical opportunity matching (Stage 2.5) with LLM"
```

---

## Task 11: Inject History Context into Stage 3 Prompt

**Files:**
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py`
- Modify: `backend/src/app/services/pipeline.py`

**Step 1: Add history context parameter to `analyze_cluster()`**

In `stage3_deep_analysis.py`, modify the `analyze_cluster()` signature (around line 163) to accept an optional `history_context` parameter:

```python
    async def analyze_cluster(
        self,
        cluster: OpportunityCluster,
        preference_profile: str = "",
        language: str = "en",
        history_context: str = "",
    ) -> dict:
```

**Step 2: Inject history context into prompt**

Inside `analyze_cluster()`, after the preference profile injection (find the line that injects the preference profile into the prompt), add:

```python
        if history_context:
            prompt += f"\n\n## Historical Context\n{history_context}"
```

**Step 3: Thread history through `analyze_all()`**

Modify `analyze_all()` signature to accept `history_contexts`:

```python
    async def analyze_all(
        self,
        clusters: list[OpportunityCluster],
        preference_profile: str = "",
        concurrency: int = 5,
        on_progress: Callable | None = None,
        max_deep_analyze: int | None = None,
        language: str = "en",
        history_contexts: dict[int, str] | None = None,
    ) -> list[dict]:
```

Then in the `analyze_cluster()` calls inside `analyze_all()`, pass the per-cluster history context:

```python
        ctx = (history_contexts or {}).get(idx, "")
        result = await self.analyze_cluster(
            cluster, preference_profile, language, history_context=ctx
        )
```

**Step 4: Build history context strings in pipeline**

In `pipeline.py` `run_for_user()`, after `_match_historical_opportunities()` and before the `analyze_all()` call, build the context strings:

```python
        # Build history context for matched clusters
        history_contexts: dict[int, str] = {}
        for idx, match in historical_matches.items():
            count = match["occurrence_count"]
            first = match.get("first_seen_at", "unknown")
            history_contexts[idx] = (
                f"This opportunity has been seen {count} time(s) before, "
                f"first appearing on {first}. It is a recurring pattern. "
                f"Consider how the situation has evolved."
            )
```

Then pass to `analyze_all()`:

```python
        opportunity_dicts = await self.deep_analyzer.analyze_all(
            shared_result.clusters,
            preference_profile=preference_profile,
            max_deep_analyze=25,
            language=user_lang,
            on_progress=...,
            history_contexts=history_contexts,
        )
```

**Step 5: Run tests**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3.py tests/services/test_pipeline.py tests/services/test_historical_matching.py -v`
Expected: All PASS

**Step 6: Commit**

```bash
git add backend/src/app/analyzers/stage3_deep_analysis.py backend/src/app/services/pipeline.py
git commit -m "feat: inject historical context into Stage 3 analysis prompt"
```

---

## Task 12: Update Frontend Types

**Files:**
- Modify: `frontend/src/api/types.ts`

**Step 1: Update `Opportunity` interface**

Add `data_signals` field and update `user_voices` type:

```typescript
// Replace the existing user_voices line:
user_voices: Array<{
  quote: string;
  source_url?: string;
  source_index?: number;
  context?: string;
  verified?: boolean;
}>;

// Add after source_posts field:
data_signals?: {
  post_count: number;
  total_upvotes: number;
  total_comments: number;
  platform_count: number;
  platforms: Record<string, number>;
  avg_post_age_days: number | null;
  has_willingness_to_pay: boolean;
  pay_signal_count: number;
  max_single_post_score: number;
};
```

**Step 2: Commit**

```bash
git add frontend/src/api/types.ts
git commit -m "feat: update Opportunity type with data_signals and verified user_voices"
```

---

## Task 13: Update Frontend Opportunity Detail — Data Signals Card

**Files:**
- Modify: `frontend/src/components/opportunity-detail.tsx`

**Step 1: Add Data Signals section**

Find the "Market Analysis" section (around line 294). Add a new section BEFORE it:

```tsx
      {/* Data Signals — Real engagement data */}
      {opportunity.data_signals && (
        <div className="space-y-3">
          <SectionTitle>{t('opportunity.dataSignals', 'Data Signals')}</SectionTitle>
          <div className="rounded-lg border border-border/50 bg-muted/30 p-4 space-y-2">
            <div className="grid grid-cols-4 gap-3">
              <Stat label={t('opportunity.posts', 'Posts')} value={opportunity.data_signals.post_count} />
              <Stat label={t('opportunity.upvotes', 'Upvotes')} value={opportunity.data_signals.total_upvotes.toLocaleString()} />
              <Stat label={t('opportunity.comments', 'Comments')} value={opportunity.data_signals.total_comments.toLocaleString()} />
              <Stat label={t('opportunity.platforms', 'Platforms')} value={opportunity.data_signals.platform_count} />
            </div>
            {opportunity.data_signals.pay_signal_count > 0 && (
              <p className="text-sm text-emerald-500 font-medium">
                {t('opportunity.paySignals', '{{count}} post(s) express willingness to pay', { count: opportunity.data_signals.pay_signal_count })}
              </p>
            )}
            {opportunity.data_signals.max_single_post_score > 0 && (
              <p className="text-xs text-muted-foreground">
                {t('opportunity.viralPost', 'Most viral post: {{score}} upvotes', { score: opportunity.data_signals.max_single_post_score })}
              </p>
            )}
          </div>
        </div>
      )}
```

**Step 2: Commit**

```bash
git add frontend/src/components/opportunity-detail.tsx
git commit -m "feat: add data signals card to opportunity detail view"
```

---

## Task 14: Update Frontend Opportunity Detail — Verified User Voices

**Files:**
- Modify: `frontend/src/components/opportunity-detail.tsx`

**Step 1: Update user_voices rendering**

Find the existing user_voices blockquote rendering (around line 220-250). Replace the voices rendering block with:

```tsx
      {opportunity.user_voices?.length > 0 && (
        <div className="space-y-2">
          {opportunity.user_voices.map((voice, i) => (
            <blockquote
              key={i}
              className={cn(
                "border-l-2 pl-3 text-sm italic text-muted-foreground",
                voice.verified ? "border-emerald-500/50" : "border-border/50 opacity-70"
              )}
            >
              <p>"{voice.quote}"</p>
              <div className="mt-1 flex items-center gap-2 text-xs not-italic">
                {voice.verified && (
                  <span className="text-emerald-500" title={t('opportunity.verifiedQuote', 'Verified from source')}>✓</span>
                )}
                {voice.source_url && (
                  <a
                    href={voice.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-primary/70 hover:text-primary underline"
                    onClick={(e) => e.stopPropagation()}
                  >
                    {t('opportunity.viewSource', 'source')}
                  </a>
                )}
                {voice.verified === false && (
                  <span className="text-muted-foreground/50">{t('opportunity.mayBeParaphrased', 'may be paraphrased')}</span>
                )}
              </div>
            </blockquote>
          ))}
        </div>
      )}
```

**Step 2: Commit**

```bash
git add frontend/src/components/opportunity-detail.tsx
git commit -m "feat: show verification status and source links for user voices"
```

---

## Task 15: Add i18n Keys

**Files:**
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Add English keys**

Find the `opportunity` section in `en.ts` and add:

```typescript
dataSignals: 'Data Signals',
posts: 'Posts',
upvotes: 'Upvotes',
comments: 'Comments',
platforms: 'Platforms',
paySignals: '{{count}} post(s) express willingness to pay',
viralPost: 'Most viral post: {{score}} upvotes',
verifiedQuote: 'Verified from source',
viewSource: 'source',
mayBeParaphrased: 'may be paraphrased',
```

**Step 2: Add Chinese keys**

Find the `opportunity` section in `zh.ts` and add:

```typescript
dataSignals: '数据信号',
posts: '帖子数',
upvotes: '点赞数',
comments: '评论数',
platforms: '平台数',
paySignals: '{{count}} 篇帖子表达了付费意愿',
viralPost: '最热帖子：{{score}} 个点赞',
verifiedQuote: '已从原帖验证',
viewSource: '来源',
mayBeParaphrased: '可能为改述',
```

**Step 3: Commit**

```bash
git add frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat: add i18n keys for data signals and verified quotes"
```

---

## Task 16: Run Full Test Suite and Build

**Step 1: Run all backend tests**

Run: `cd backend && python -m pytest tests/ -v`
Expected: All PASS

**Step 2: Run frontend build**

Run: `cd frontend && npm run build`
Expected: Build succeeds with no type errors

**Step 3: Run frontend lint**

Run: `cd frontend && npm run lint`
Expected: No errors

**Step 4: Final commit if any fixes needed**

If any issues were found and fixed, commit the fixes.

---

## Task 17: Squash into Feature Commit

**Step 1: Review all changes**

Run: `git log --oneline` to see all commits from this implementation.

**Step 2: Create a summary commit message**

If the user prefers, squash all Phase 1 commits into a single feature commit. Otherwise, the individual commits are well-organized and can be kept as-is.
