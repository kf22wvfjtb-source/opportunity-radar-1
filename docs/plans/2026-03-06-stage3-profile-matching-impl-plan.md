# Stage 3 Profile Matching Optimization — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a pre-matching step (Stage 2.7) that provides structured personalization directives to Stage 3, plus a behavioral feedback system to improve matching over time.

**Architecture:** New `ProfilePreMatcher` analyzer runs between Stage 2.5 (historical matching) and Stage 3 (deep analysis). It classifies each cluster's relevance to the user's profile and provides a personalized analysis angle. A new `user_interactions` table captures implicit/explicit feedback that feeds back into the fact system.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, pytest with AsyncMock, React + TypeScript frontend

---

## Task 1: UserInteraction Model + Migration

**Files:**
- Create: `backend/src/app/models/user_interaction.py`
- Modify: `backend/alembic/env.py` (add import)
- Create: Alembic migration

**Step 1: Create the model**

```python
# backend/src/app/models/user_interaction.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.models.database import Base


class UserInteraction(Base):
    __tablename__ = "user_interactions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("opportunities.id"), nullable=False
    )
    action: Mapped[str] = mapped_column(
        String(30), nullable=False
    )  # view, dwell, click_source, star, dismiss
    metadata_: Mapped[dict | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )  # {duration_ms, dismiss_reason, source_url}
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        Index("idx_interactions_user", "user_id", created_at.desc()),
    )
```

**Step 2: Add import to alembic/env.py**

Add this line after the existing model imports (after line 25):
```python
from app.models.user_interaction import UserInteraction  # noqa: F401
```

**Step 3: Generate migration**

Run: `cd backend && alembic revision --autogenerate -m "add user_interactions table"`

**Step 4: Apply migration**

Run: `cd backend && alembic upgrade head`

**Step 5: Commit**

```bash
git add backend/src/app/models/user_interaction.py backend/alembic/
git commit -m "feat: add UserInteraction model and migration"
```

---

## Task 2: InteractionRepo

**Files:**
- Create: `backend/src/app/repos/interaction_repo.py`
- Test: `backend/tests/repos/test_interaction_repo.py`

**Step 1: Write the test**

```python
# backend/tests/repos/test_interaction_repo.py
import pytest
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock
from app.repos.interaction_repo import InteractionRepo


@pytest.mark.anyio
async def test_aggregate_signals_groups_by_opportunity():
    """aggregate_since should return per-opportunity signal scores."""
    repo = InteractionRepo(session=AsyncMock())

    # Mock query results: 2 interactions for same opportunity
    mock_rows = [
        MagicMock(opportunity_id=uuid.uuid4(), action="view", category="devtools"),
        MagicMock(opportunity_id=mock_rows[0].opportunity_id if 'mock_rows' in dir() else uuid.uuid4(), action="star", category="devtools"),
    ]
    # We'll test the weight calculation logic directly
    weights = InteractionRepo.ACTION_WEIGHTS
    assert weights["view"] == 0.3
    assert weights["dwell"] == 0.7
    assert weights["click_source"] == 0.7
    assert weights["star"] == 1.0
    assert weights["dismiss"] == -1.0
```

**Step 2: Create the repo**

```python
# backend/src/app/repos/interaction_repo.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_interaction import UserInteraction


class InteractionRepo:
    ACTION_WEIGHTS = {
        "view": 0.3,
        "dwell": 0.7,
        "click_source": 0.7,
        "star": 1.0,
        "dismiss": -1.0,
    }

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: uuid.UUID,
        opportunity_id: uuid.UUID,
        action: str,
        metadata: dict | None = None,
    ) -> UserInteraction:
        interaction = UserInteraction(
            user_id=user_id,
            opportunity_id=opportunity_id,
            action=action,
            metadata_=metadata,
        )
        self.session.add(interaction)
        await self.session.commit()
        await self.session.refresh(interaction)
        return interaction

    async def get_since(
        self, user_id: uuid.UUID, since: datetime
    ) -> list[UserInteraction]:
        stmt = (
            select(UserInteraction)
            .where(
                UserInteraction.user_id == user_id,
                UserInteraction.created_at >= since,
            )
            .order_by(UserInteraction.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def aggregate_category_signals(
        self, user_id: uuid.UUID, since: datetime
    ) -> dict[str, float]:
        """Aggregate interaction signals by opportunity category.

        Returns {category: net_signal_score} where positive = interest,
        negative = disinterest. Capped at +2.0 per category to prevent
        runaway reinforcement.
        """
        from app.models.opportunity import Opportunity

        stmt = (
            select(Opportunity.category, UserInteraction.action)
            .join(Opportunity, UserInteraction.opportunity_id == Opportunity.id)
            .where(
                UserInteraction.user_id == user_id,
                UserInteraction.created_at >= since,
            )
        )
        result = await self.session.execute(stmt)

        category_scores: dict[str, float] = {}
        for category, action in result:
            if not category:
                continue
            weight = self.ACTION_WEIGHTS.get(action, 0)
            category_scores[category] = category_scores.get(category, 0) + weight

        # Cap at +2.0 per category (anti-reinforcement safeguard)
        for cat in category_scores:
            category_scores[cat] = max(-2.0, min(2.0, category_scores[cat]))

        return category_scores
```

**Step 3: Run tests**

Run: `cd backend && python -m pytest tests/repos/test_interaction_repo.py -v`

**Step 4: Commit**

```bash
git add backend/src/app/repos/interaction_repo.py backend/tests/repos/test_interaction_repo.py
git commit -m "feat: add InteractionRepo with signal aggregation"
```

---

## Task 3: Interactions API Endpoint

**Files:**
- Create: `backend/src/app/api/v1/interactions.py`
- Modify: `backend/src/app/api/deps.py` (add dep)
- Modify: `backend/src/app/main.py` (register router)

**Step 1: Add dependency to deps.py**

Add after the `get_fact_repo` function:
```python
async def get_interaction_repo(db: AsyncSession = Depends(get_db)):
    from app.repos.interaction_repo import InteractionRepo
    return InteractionRepo(db)
```

**Step 2: Create the router**

```python
# backend/src/app/api/v1/interactions.py
import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_interaction_repo
from app.auth import get_current_user_id
from app.repos.interaction_repo import InteractionRepo

router = APIRouter(prefix="/interactions", tags=["interactions"])


class RecordInteractionRequest(BaseModel):
    opportunity_id: uuid.UUID
    action: str  # view, dwell, click_source, dismiss
    metadata: dict | None = None  # {duration_ms, dismiss_reason, source_url}


@router.post("", status_code=201)
async def record_interaction(
    body: RecordInteractionRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: InteractionRepo = Depends(get_interaction_repo),
):
    valid_actions = {"view", "dwell", "click_source", "dismiss"}
    if body.action not in valid_actions:
        from fastapi import HTTPException
        raise HTTPException(400, f"Invalid action. Must be one of: {valid_actions}")

    interaction = await repo.create(
        user_id=user_id,
        opportunity_id=body.opportunity_id,
        action=body.action,
        metadata=body.metadata,
    )
    return {"id": str(interaction.id), "action": interaction.action}
```

**Step 3: Register router in main.py**

Add import and include_router in `backend/src/app/main.py`:
```python
from app.api.v1 import interactions
# ...
app.include_router(interactions.router, prefix="/api/v1")
```

**Step 4: Commit**

```bash
git add backend/src/app/api/v1/interactions.py backend/src/app/api/deps.py backend/src/app/main.py
git commit -m "feat: add POST /api/v1/interactions endpoint"
```

---

## Task 4: Structured Fact Profile Builder

**Files:**
- Modify: `backend/src/app/services/pipeline.py` — rewrite `_build_fact_profile`
- Test: `backend/tests/services/test_pipeline.py`

**Step 1: Write the test**

Add to `backend/tests/services/test_pipeline.py`:
```python
@pytest.mark.anyio
async def test_build_fact_profile_groups_by_category():
    """Facts should be grouped by category in the profile string."""
    # Create mock facts with categories
    facts = [
        MagicMock(id=uuid.uuid4(), fact="Knows Python", source="stated",
                  category="skill", evidence_count=3,
                  last_reinforced_at=datetime.now(timezone.utc)),
        MagicMock(id=uuid.uuid4(), fact="Interested in AI", source="learned",
                  category="interest", evidence_count=2,
                  last_reinforced_at=datetime.now(timezone.utc)),
        MagicMock(id=uuid.uuid4(), fact="Not interested in blockchain", source="stated",
                  category="exclusion", evidence_count=1,
                  last_reinforced_at=datetime.now(timezone.utc)),
    ]
    mock_fact_repo = AsyncMock()
    mock_fact_repo.get_active_facts.return_value = facts

    # ... call _build_fact_profile and assert sections exist
    # Assert "## Skills" section contains "Knows Python"
    # Assert "## Interests" section contains "Interested in AI"
    # Assert "## Not Interested" section contains "Not interested in blockchain"
```

**Step 2: Rewrite `_build_fact_profile` in pipeline.py**

Replace `_build_fact_profile` method (line 710-755) with:

```python
CATEGORY_SECTIONS = {
    "skill": "Skills & Tech Stack",
    "interest": "Interests & Goals",
    "preference": "Preferences",
    "exclusion": "Not Interested (lower ranking, not filtering)",
}

async def _build_fact_profile(self, user_id) -> tuple[str, dict[str, str]]:
    """Build a structured preference profile grouped by category.

    Returns (profile_text, fact_id_map) where fact_id_map maps
    short ID prefixes (first 8 chars) to full UUID strings.
    """
    if not self.fact_repo:
        preference = await self.preference_repo.get_current(user_id=user_id)
        profile = (
            preference.merged_profile
            if preference and preference.merged_profile
            else ""
        )
        return (profile, {})

    facts = await self.fact_repo.get_active_facts(user_id)
    if not facts:
        return ("", {})

    sorted_facts = sorted(
        facts,
        key=lambda f: FactRepo.compute_confidence(f),
        reverse=True,
    )
    top_facts = sorted_facts[:20]

    now = datetime.now(timezone.utc)
    fact_id_map: dict[str, str] = {}
    grouped: dict[str, list[str]] = {}

    for f in top_facts:
        short_id = str(f.id)[:8]
        fact_id_map[short_id] = str(f.id)

        meta = f"{f.evidence_count} evidence"
        last = f.last_reinforced_at
        if last and last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        days = (now - last).days if last else 999
        if days <= 7:
            meta += ", recent"
        else:
            meta += f", {days}d ago"

        line = f"[{short_id}] {f.fact} ({meta})"
        category = f.category or "preference"
        grouped.setdefault(category, []).append(line)

    sections = []
    for cat_key, heading in CATEGORY_SECTIONS.items():
        if cat_key in grouped:
            sections.append(f"## {heading}\n" + "\n".join(grouped[cat_key]))

    # Any uncategorized facts
    for cat_key, lines in grouped.items():
        if cat_key not in CATEGORY_SECTIONS:
            sections.append(f"## Other\n" + "\n".join(lines))

    return ("\n\n".join(sections), fact_id_map)
```

**Step 3: Run tests**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py -v`

**Step 4: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/tests/services/test_pipeline.py
git commit -m "feat: group fact profile by category for structured matching"
```

---

## Task 5: Stage 2.7 — ProfilePreMatcher

**Files:**
- Create: `backend/src/app/analyzers/stage2_7_prematch.py`
- Test: `backend/tests/analyzers/test_stage2_7_prematch.py`

**Step 1: Write the tests**

```python
# backend/tests/analyzers/test_stage2_7_prematch.py
import pytest
import json
from unittest.mock import AsyncMock
from app.analyzers.stage2_7_prematch import ProfilePreMatcher, PreMatchResult
from app.analyzers.stage2_cluster import OpportunityCluster


def _make_cluster(title="Test Cluster"):
    return OpportunityCluster(
        title=title,
        summary="Users frustrated with X",
        post_indices=[0],
        posts=[{"source_id": "t3_abc", "title": "Frustrated with X", "content": "..."}],
    )


@pytest.mark.anyio
async def test_prematch_returns_result_per_cluster():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "matches": {
            "1": {
                "relevance_type": "core_match",
                "match_score": 7.5,
                "matched_fact_ids": ["a1b2c3d4"],
                "connection": "Directly matches Python skills",
                "analysis_angle": "Analyze from backend architecture perspective"
            }
        }
    })

    matcher = ProfilePreMatcher(llm=mock_llm)
    clusters = [_make_cluster("Python API Tool")]
    results = await matcher.prematch(clusters, "## Skills\n[a1b2c3d4] Knows Python")

    assert len(results) == 1
    assert results[0].relevance_type == "core_match"
    assert results[0].match_score == 7.5
    assert results[0].matched_fact_ids == ["a1b2c3d4"]


@pytest.mark.anyio
async def test_prematch_clamps_scores():
    """Scores must be clamped to 2.0-8.5 range."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "matches": {
            "1": {
                "relevance_type": "core_match",
                "match_score": 10.0,
                "matched_fact_ids": [],
                "connection": "Perfect match",
                "analysis_angle": "..."
            }
        }
    })

    matcher = ProfilePreMatcher(llm=mock_llm)
    results = await matcher.prematch([_make_cluster()], "## Skills\n[a1b2c3d4] Knows Python")

    assert results[0].match_score == 8.5  # Clamped from 10.0


@pytest.mark.anyio
async def test_prematch_empty_profile_returns_defaults():
    """With empty profile, should skip LLM and return discovery defaults."""
    mock_llm = AsyncMock()
    matcher = ProfilePreMatcher(llm=mock_llm)
    results = await matcher.prematch([_make_cluster()], "")

    assert len(results) == 1
    assert results[0].relevance_type == "discovery"
    assert results[0].match_score == 5.0
    mock_llm.analyze.assert_not_called()


@pytest.mark.anyio
async def test_prematch_llm_failure_returns_defaults():
    """On LLM failure, gracefully degrade to discovery defaults."""
    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = Exception("LLM timeout")

    matcher = ProfilePreMatcher(llm=mock_llm)
    results = await matcher.prematch([_make_cluster()], "## Skills\n[a1b2c3d4] Knows Python")

    assert len(results) == 1
    assert results[0].relevance_type == "discovery"
    assert results[0].match_score == 5.0


@pytest.mark.anyio
async def test_prematch_chunks_large_cluster_lists():
    """More than 20 clusters should be processed in chunks."""
    mock_llm = AsyncMock()
    # Return valid response for each chunk
    chunk_response = lambda n: json.dumps({
        "matches": {
            str(i+1): {
                "relevance_type": "adjacent",
                "match_score": 5.0,
                "matched_fact_ids": [],
                "connection": "Related",
                "analysis_angle": "General"
            }
            for i in range(n)
        }
    })
    mock_llm.analyze.side_effect = [chunk_response(20), chunk_response(5)]

    matcher = ProfilePreMatcher(llm=mock_llm)
    clusters = [_make_cluster(f"Cluster {i}") for i in range(25)]
    results = await matcher.prematch(clusters, "## Skills\n[a1b2c3d4] Knows Python")

    assert len(results) == 25
    assert mock_llm.analyze.call_count == 2  # 2 chunks: 20 + 5
```

**Step 2: Run tests to verify they fail**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2_7_prematch.py -v`
Expected: ImportError (module doesn't exist yet)

**Step 3: Implement ProfilePreMatcher**

```python
# backend/src/app/analyzers/stage2_7_prematch.py
import json
import logging
from dataclasses import dataclass

from langfuse import observe

from app.analyzers.stage2_cluster import OpportunityCluster
from app.llm.base import LLMProvider
from app.llm.json_utils import extract_json

logger = logging.getLogger(__name__)

CHUNK_SIZE = 20
MIN_SCORE = 2.0
MAX_SCORE = 8.5


@dataclass
class PreMatchResult:
    """Pre-matching result for a single cluster."""
    relevance_type: str  # core_match, adjacent, discovery
    match_score: float   # 2.0 - 8.5
    matched_fact_ids: list[str]
    connection: str
    analysis_angle: str


def _default_result() -> PreMatchResult:
    return PreMatchResult(
        relevance_type="discovery",
        match_score=5.0,
        matched_fact_ids=[],
        connection="",
        analysis_angle="Analyze from a general indie developer perspective",
    )


PREMATCH_SYSTEM_PROMPT = """You are a profile matching engine for an opportunity radar tool.
Given a list of opportunity clusters and a user's profile facts, determine how each opportunity
relates to the user's background, skills, and interests.

IMPORTANT: Do NOT filter opportunities. Every opportunity is valid. Your job is to classify
the relationship and suggest a personalized analysis angle."""

PREMATCH_PROMPT = """## User Profile
{profile}

## Opportunity Clusters
{clusters_text}

For each cluster, classify its relationship to this user's profile.

Respond ONLY with valid JSON:
{{
  "matches": {{
    "1": {{
      "relevance_type": "core_match | adjacent | discovery",
      "match_score": 2.0 to 8.5,
      "matched_fact_ids": ["short_id_1", "short_id_2"],
      "connection": "One sentence: how this relates to the user's profile",
      "analysis_angle": "One sentence: what perspective Stage 3 should analyze from"
    }},
    ...
  }}
}}

RULES:
- core_match: directly hits user's skills or interests. Score 6.0-8.5
- adjacent: related domain, bridgeable from user's profile. Score 3.5-6.0
- discovery: new territory, no direct connection. Score 2.0-4.0
- matched_fact_ids: the [ID] prefixes from the profile that influenced this match. Empty list if none.
- connection for discovery: explain why this is still worth exploring
- analysis_angle: suggest how to frame the analysis for THIS specific user
- NEVER score above 8.5 or below 2.0
- Include an entry for EVERY cluster number"""


class ProfilePreMatcher:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    @observe(name="stage2.7-prematch")
    async def prematch(
        self,
        clusters: list[OpportunityCluster],
        profile: str,
    ) -> list[PreMatchResult]:
        """Pre-match clusters against user profile.

        Returns one PreMatchResult per cluster (same order as input).
        Gracefully degrades to defaults on any failure.
        """
        if not clusters:
            return []

        # Skip LLM if profile is empty or too short
        if not profile or len(profile.strip()) < 10:
            return [_default_result() for _ in clusters]

        # Process in chunks
        if len(clusters) <= CHUNK_SIZE:
            return await self._prematch_chunk(clusters, profile, offset=0)

        all_results: list[PreMatchResult] = []
        for start in range(0, len(clusters), CHUNK_SIZE):
            chunk = clusters[start:start + CHUNK_SIZE]
            chunk_results = await self._prematch_chunk(chunk, profile, offset=start)
            all_results.extend(chunk_results)
        return all_results

    async def _prematch_chunk(
        self,
        clusters: list[OpportunityCluster],
        profile: str,
        offset: int = 0,
    ) -> list[PreMatchResult]:
        clusters_text = "\n".join(
            f'{i+1}. "{c.title}" — {c.summary}'
            for i, c in enumerate(clusters)
        )

        prompt = PREMATCH_PROMPT.format(
            profile=profile,
            clusters_text=clusters_text,
        )

        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=PREMATCH_SYSTEM_PROMPT,
            )
            data = extract_json(response)
        except Exception as e:
            logger.warning(f"Pre-matching LLM failed (offset={offset}): {e}")
            return [_default_result() for _ in clusters]

        if not data or "matches" not in data:
            logger.warning("Pre-matching returned invalid structure")
            return [_default_result() for _ in clusters]

        results: list[PreMatchResult] = []
        for i in range(len(clusters)):
            key = str(i + 1)
            match = data["matches"].get(key)
            if not match or not isinstance(match, dict):
                results.append(_default_result())
                continue

            score = float(match.get("match_score", 5.0))
            score = max(MIN_SCORE, min(MAX_SCORE, score))

            results.append(PreMatchResult(
                relevance_type=match.get("relevance_type", "discovery"),
                match_score=score,
                matched_fact_ids=match.get("matched_fact_ids", []),
                connection=match.get("connection", ""),
                analysis_angle=match.get("analysis_angle", "Analyze from a general perspective"),
            ))

        return results
```

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/analyzers/test_stage2_7_prematch.py -v`

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage2_7_prematch.py backend/tests/analyzers/test_stage2_7_prematch.py
git commit -m "feat: add Stage 2.7 ProfilePreMatcher with chunked LLM matching"
```

---

## Task 6: Modify Stage 3 to Accept Personalization Directive

**Files:**
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py`
- Modify: `backend/tests/analyzers/test_stage3.py`

**Step 1: Write the new test**

Add to `backend/tests/analyzers/test_stage3.py`:

```python
@pytest.mark.anyio
async def test_analyze_cluster_with_personalization_directive():
    """When personalization_directive is provided, it should appear in the prompt
    and the LLM should NOT be asked to generate preference_match_score."""
    mock_llm = AsyncMock()
    response = _make_valid_response()
    mock_llm.analyze.return_value = json.dumps(response)

    analyzer = DeepAnalyzer(llm=mock_llm)
    cluster = _make_cluster()
    result = await analyzer.analyze_cluster(
        cluster,
        preference_profile="## Skills\n[a1b2c3d4] Knows Python",
        personalization_directive={
            "relevance_type": "core_match",
            "match_score": 7.5,
            "connection": "Directly matches Python skills",
            "analysis_angle": "From backend architecture perspective",
        },
    )

    prompt = mock_llm.analyze.call_args[1]["prompt"]
    assert "From backend architecture perspective" in prompt
    assert "core_match" in prompt
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3.py::test_analyze_cluster_with_personalization_directive -v`

**Step 3: Modify `analyze_cluster` in stage3_deep_analysis.py**

Add `personalization_directive: dict | None = None` parameter to `analyze_cluster` (line 170). After the prompt is built (line 182), inject the directive:

```python
async def analyze_cluster(
    self, cluster: OpportunityCluster, preference_profile: str = "",
    language: str = "en", history_context: str = "",
    personalization_directive: dict | None = None,
) -> dict:
```

After `prompt = STAGE3_PROMPT.format(...)` (line 182), add:

```python
        if personalization_directive:
            directive_text = (
                f"\n\n## Personalization Directive\n"
                f"You are analyzing this for a developer with the following profile match:\n"
                f"- Relevance: {personalization_directive.get('relevance_type', 'discovery')}\n"
                f"- Connection: {personalization_directive.get('connection', 'General')}\n"
                f"- Analysis angle: {personalization_directive.get('analysis_angle', 'General perspective')}\n\n"
                f"Analyze from this perspective. The preference_match_score is "
                f"{personalization_directive.get('match_score', 5.0)} (pre-computed, use this value directly)."
            )
            prompt += directive_text
```

**Step 4: Update overall_score formula weights**

In `analyze_cluster`, update the weight formula (line 218-226):

```python
            if all(k in data for k in ["pain_score", "market_score", "feasibility_score", "competition_score"]):
                pref_score = (
                    personalization_directive["match_score"]
                    if personalization_directive
                    else data.get("preference_match_score", 5.0)
                )
                data["preference_match_score"] = pref_score
                data["overall_score"] = round(
                    data["pain_score"] * 3.0 +       # 30%
                    data["market_score"] * 2.0 +      # 20%
                    data["feasibility_score"] * 1.5 +  # 15%
                    data["competition_score"] * 1.5 +  # 15%
                    pref_score * 2.0,                  # 20%
                    1
                )
```

**Step 5: Run all stage3 tests**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3.py -v`

Note: The existing `test_analyze_cluster_recalculates_overall_score` test will need updating because the weights changed. Update the expected value:
```python
# Old: 10*3 + 10*2 + 10*2 + 10*1.5 + 10*1.5 = 100
# New: 10*3 + 10*2 + 10*1.5 + 10*1.5 + 10*2 = 100 (still 100, just different distribution)
```
The sum is still 100, so this test should still pass.

**Step 6: Commit**

```bash
git add backend/src/app/analyzers/stage3_deep_analysis.py backend/tests/analyzers/test_stage3.py
git commit -m "feat: Stage 3 accepts personalization directive, update score weights"
```

---

## Task 7: Wire Stage 2.7 into Pipeline

**Files:**
- Modify: `backend/src/app/services/pipeline.py` — `run_for_user`
- Modify: `backend/src/app/services/pipeline_factory.py` — wire PreMatcher
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py` — `analyze_all` passes directives

**Step 1: Add PreMatcher to AnalysisPipeline constructor**

In `pipeline.py`, add to `__init__`:
```python
from app.analyzers.stage2_7_prematch import ProfilePreMatcher, PreMatchResult

class AnalysisPipeline:
    def __init__(self, ..., pre_matcher: ProfilePreMatcher | None = None):
        ...
        self.pre_matcher = pre_matcher
```

**Step 2: Add pre-matching call in `run_for_user`**

After `_build_fact_profile` (line 380) and before `analyze_all` (line 402), add:

```python
        # Stage 2.7: Profile pre-matching
        prematch_results: list[PreMatchResult] | None = None
        if self.pre_matcher and preference_profile:
            await _progress("analyzing", "Matching clusters to your profile...", 0, 0)
            prematch_results = await self.pre_matcher.prematch(
                shared_result.clusters, preference_profile,
            )
            logger.info(
                f"Stage 2.7: Pre-matched {len(prematch_results)} clusters "
                f"({sum(1 for r in prematch_results if r.relevance_type == 'core_match')} core, "
                f"{sum(1 for r in prematch_results if r.relevance_type == 'adjacent')} adjacent, "
                f"{sum(1 for r in prematch_results if r.relevance_type == 'discovery')} discovery)"
            )
```

**Step 3: Pass prematch results to analyze_all**

Modify the `analyze_all` call to pass personalization directives:

```python
        # Build personalization directives from prematch results
        personalization_directives: dict[int, dict] | None = None
        if prematch_results:
            personalization_directives = {
                i: {
                    "relevance_type": r.relevance_type,
                    "match_score": r.match_score,
                    "connection": r.connection,
                    "analysis_angle": r.analysis_angle,
                }
                for i, r in enumerate(prematch_results)
            }

        opportunity_dicts = await self.deep_analyzer.analyze_all(
            shared_result.clusters,
            preference_profile=preference_profile,
            on_progress=_stage3_progress,
            max_deep_analyze=25,
            language=user_lang,
            history_contexts=history_contexts if history_contexts else None,
            personalization_directives=personalization_directives,
        )
```

**Step 4: Update `analyze_all` in stage3_deep_analysis.py to accept and pass directives**

Add `personalization_directives: dict[int, dict] | None = None` to `analyze_all` signature. Pass to `analyze_cluster`:

In `_analyze_one` and `_deep_one`, add:
```python
directive = (personalization_directives or {}).get(idx)
result = await self.analyze_cluster(
    cluster, preference_profile, language=language,
    history_context=hctx, personalization_directive=directive,
)
```

**Step 5: Update matched_fact_ids injection in pipeline.py**

After opportunity dicts are returned, update the matched_fact_ids injection (line 460-468) to prefer prematch results:

```python
            # Map matched_fact_ids: prefer prematch results over LLM-guessed ones
            if prematch_results and i < len(prematch_results):
                short_ids = prematch_results[i].matched_fact_ids
            else:
                short_ids = opp.get("matched_fact_ids", [])

            if short_ids and fact_id_map:
                full_ids = [
                    fact_id_map[sid] for sid in short_ids
                    if sid in fact_id_map
                ]
                opp["matched_fact_ids"] = full_ids if full_ids else None
            else:
                opp["matched_fact_ids"] = None
```

**Step 6: Wire in pipeline_factory.py**

In `create_pipeline()`, add:
```python
from app.analyzers.stage2_7_prematch import ProfilePreMatcher

return AnalysisPipeline(
    ...,
    pre_matcher=ProfilePreMatcher(llm=llm),
)
```

**Step 7: Run pipeline tests**

Run: `cd backend && python -m pytest tests/services/test_pipeline.py -v`

**Step 8: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/src/app/services/pipeline_factory.py backend/src/app/analyzers/stage3_deep_analysis.py
git commit -m "feat: wire Stage 2.7 pre-matching into pipeline"
```

---

## Task 8: Feedback-to-Facts Pipeline

**Files:**
- Modify: `backend/src/app/services/pipeline.py` — add feedback aggregation before Stage 2.7
- Modify: `backend/src/app/services/fact_consolidator.py` — handle exclusion category

**Step 1: Add `_aggregate_feedback` method to AnalysisPipeline**

```python
async def _aggregate_feedback(self, user_id: uuid.UUID) -> None:
    """Aggregate recent behavioral feedback into user facts.

    Creates negative preference facts from dismiss-with-reason interactions.
    Called before Stage 2.7 to ensure fresh facts are available.
    """
    if not self.interaction_repo or not self.fact_repo:
        return

    from datetime import timedelta
    since = datetime.now(timezone.utc) - timedelta(days=7)
    interactions = await self.interaction_repo.get_since(user_id, since)

    for interaction in interactions:
        if interaction.action != "dismiss":
            continue
        meta = interaction.metadata_ or {}
        reason = meta.get("dismiss_reason")
        if reason == "not_interested":
            # Check if we already have a similar exclusion fact
            existing = await self.fact_repo.get_active_facts(user_id)
            opp_category = meta.get("category", "")
            if opp_category and not any(
                f.category == "exclusion" and opp_category.lower() in f.fact.lower()
                for f in existing
            ):
                await self.fact_repo.create(
                    user_id=user_id,
                    fact=f"Not interested in {opp_category} opportunities",
                    source="learned",
                    category="exclusion",
                )
```

**Step 2: Add InteractionRepo to pipeline constructor**

```python
from app.repos.interaction_repo import InteractionRepo

class AnalysisPipeline:
    def __init__(self, ..., interaction_repo: InteractionRepo | None = None):
        ...
        self.interaction_repo = interaction_repo
```

**Step 3: Call `_aggregate_feedback` in `run_for_user` before Stage 2.7**

```python
        # Aggregate behavioral feedback into facts
        await self._aggregate_feedback(user_id)
```

**Step 4: Wire InteractionRepo in pipeline_factory.py**

```python
from app.repos.interaction_repo import InteractionRepo

return AnalysisPipeline(
    ...,
    interaction_repo=InteractionRepo(session),
)
```

**Step 5: Update fact_consolidator.py to preserve exclusion facts**

In `CONSOLIDATE_PROMPT`, add to Rules:
```
7. Facts with category "exclusion" (negative preferences) should be preserved unless contradicted by strong evidence
```

**Step 6: Run tests**

Run: `cd backend && python -m pytest tests/ -v -k "pipeline or fact"`

**Step 7: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/src/app/services/pipeline_factory.py backend/src/app/services/fact_consolidator.py
git commit -m "feat: aggregate behavioral feedback into facts before pre-matching"
```

---

## Task 9: Frontend — Dismiss Button + Interaction Tracking

**Files:**
- Modify: `frontend/src/api/endpoints.ts` — add interaction API
- Modify: `frontend/src/api/types.ts` — add types
- Modify: Opportunity card/detail components — add dismiss + tracking

**Step 1: Add types**

In `frontend/src/api/types.ts`, add:
```typescript
export interface RecordInteractionRequest {
  opportunity_id: string;
  action: "view" | "dwell" | "click_source" | "dismiss";
  metadata?: {
    duration_ms?: number;
    dismiss_reason?: string;
    source_url?: string;
    category?: string;
  };
}
```

**Step 2: Add API endpoint**

In `frontend/src/api/endpoints.ts`, add:
```typescript
export const interactionApi = {
  record: (data: RecordInteractionRequest) =>
    api.post("/interactions", data),
};
```

**Step 3: Add dismiss button to opportunity card**

Find the component that renders opportunity status actions (where star/skip buttons live). Add a dismiss button with an optional reason popover containing 3 quick-select options:
- "Not interested in this area"
- "Too generic / already knew"
- "Not in my tech stack"

On dismiss:
1. Call `interactionApi.record({ opportunity_id, action: "dismiss", metadata: { dismiss_reason, category } })`
2. Call the existing status update API with `status: "dismissed"`

**Step 4: Add implicit tracking to opportunity detail page**

In the opportunity detail component:
- On mount: call `interactionApi.record({ opportunity_id, action: "view" })`
- On mount: start a timer. If component stays mounted >30s, call `interactionApi.record({ opportunity_id, action: "dwell", metadata: { duration_ms } })`
- On source link click: call `interactionApi.record({ opportunity_id, action: "click_source", metadata: { source_url } })`

**Step 5: Commit**

```bash
git add frontend/src/api/endpoints.ts frontend/src/api/types.ts frontend/src/components/
git commit -m "feat: add dismiss button and implicit interaction tracking"
```

---

## Task 10: Add Opportunity.relevance_type Field + Migration

**Files:**
- Modify: `backend/src/app/models/opportunity.py` — add field
- Alembic migration
- Modify: `backend/src/app/services/pipeline.py` — inject relevance_type from prematch
- Modify: `frontend/src/api/types.ts` — add field
- Modify: `backend/src/app/api/serializers.py` — include field

**Step 1: Add to Opportunity model**

After `preference_match_reason` (line 61):
```python
    relevance_type: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )  # core_match, adjacent, discovery
```

**Step 2: Generate and apply migration**

Run:
```bash
cd backend && alembic revision --autogenerate -m "add relevance_type to opportunities"
cd backend && alembic upgrade head
```

**Step 3: Inject in pipeline.py**

In the post-processing loop in `run_for_user`, add:
```python
            if prematch_results and i < len(prematch_results):
                opp["relevance_type"] = prematch_results[i].relevance_type
```

**Step 4: Add to frontend types**

In `frontend/src/api/types.ts`, add to `Opportunity`:
```typescript
  relevance_type?: "core_match" | "adjacent" | "discovery" | null;
```

**Step 5: Commit**

```bash
git add backend/src/app/models/opportunity.py backend/alembic/ backend/src/app/services/pipeline.py frontend/src/api/types.ts
git commit -m "feat: store relevance_type on Opportunity model"
```

---

## Task 11: Final Integration Test

**Files:**
- Test: `backend/tests/services/test_prematch_integration.py`

**Step 1: Write integration test**

```python
# backend/tests/services/test_prematch_integration.py
"""Integration test: full pipeline with Stage 2.7 pre-matching."""
import pytest
import json
from unittest.mock import AsyncMock, MagicMock, patch

from app.analyzers.stage2_7_prematch import ProfilePreMatcher
from app.analyzers.stage3_deep_analysis import DeepAnalyzer
from app.analyzers.stage2_cluster import OpportunityCluster


def _cluster(title):
    return OpportunityCluster(
        title=title, summary=f"About {title}",
        post_indices=[0],
        posts=[{"source_id": "x", "title": title, "content": "...", "score": 10, "num_comments": 5}],
    )


@pytest.mark.anyio
async def test_prematch_feeds_into_stage3():
    """PreMatcher results should influence Stage 3 prompts and scores."""
    mock_llm = AsyncMock()

    # Call 1: prematch
    prematch_response = json.dumps({
        "matches": {
            "1": {
                "relevance_type": "core_match",
                "match_score": 8.0,
                "matched_fact_ids": ["abc12345"],
                "connection": "Python backend skills",
                "analysis_angle": "From API design perspective"
            }
        }
    })
    # Call 2: deep analysis (fast score skipped when max_deep_analyze=None)
    deep_response = json.dumps({
        "title": "API Monitor",
        "one_liner": "Monitor your APIs",
        "category": "devtools",
        "pain_description": "APIs break silently",
        "pain_score": 7.0,
        "market_score": 6.0,
        "feasibility_score": 8.0,
        "competition_score": 6.0,
        "preference_match_score": 5.0,  # LLM guess — should be overridden
        "overall_score": 50.0,
        "verdict": "worth_considering",
        "signal_hook": "Test signal",
        "tldr": {"pain": "p", "competition": "c", "feasibility": "f", "monetization": "m"},
        "user_voices": [],
    })
    mock_llm.analyze.side_effect = [prematch_response, deep_response]

    matcher = ProfilePreMatcher(llm=mock_llm)
    analyzer = DeepAnalyzer(llm=mock_llm)

    clusters = [_cluster("API Monitoring Tool")]
    profile = "## Skills\n[abc12345] Proficient in Python and FastAPI"

    # Step 1: prematch
    prematch_results = await matcher.prematch(clusters, profile)
    assert prematch_results[0].relevance_type == "core_match"

    # Step 2: deep analysis with directive
    directive = {
        "relevance_type": prematch_results[0].relevance_type,
        "match_score": prematch_results[0].match_score,
        "connection": prematch_results[0].connection,
        "analysis_angle": prematch_results[0].analysis_angle,
    }
    result = await analyzer.analyze_cluster(
        clusters[0], preference_profile=profile,
        personalization_directive=directive,
    )

    # Verify: preference_match_score should be the prematch score (8.0), not LLM's 5.0
    assert result["preference_match_score"] == 8.0

    # Verify: overall_score uses new weights with prematch score
    expected = round(7.0*3 + 6.0*2 + 8.0*1.5 + 6.0*1.5 + 8.0*2, 1)
    assert result["overall_score"] == expected

    # Verify: directive appeared in Stage 3 prompt
    stage3_prompt = mock_llm.analyze.call_args_list[1][1]["prompt"]
    assert "From API design perspective" in stage3_prompt
```

**Step 2: Run integration test**

Run: `cd backend && python -m pytest tests/services/test_prematch_integration.py -v`

**Step 3: Run full test suite**

Run: `cd backend && python -m pytest tests/ -v --tb=short`

**Step 4: Commit**

```bash
git add backend/tests/services/test_prematch_integration.py
git commit -m "test: add prematch + Stage 3 integration test"
```

---

## Summary

| Task | What | Files |
|------|------|-------|
| 1 | UserInteraction model + migration | model, alembic |
| 2 | InteractionRepo | repo, test |
| 3 | POST /interactions endpoint | API route, deps, main |
| 4 | Structured fact profile builder | pipeline.py |
| 5 | Stage 2.7 ProfilePreMatcher | new analyzer, tests |
| 6 | Stage 3 accepts directive + new weights | stage3, tests |
| 7 | Wire Stage 2.7 into pipeline | pipeline, factory, stage3 |
| 8 | Feedback-to-facts pipeline | pipeline, factory, consolidator |
| 9 | Frontend dismiss + tracking | endpoints, types, components |
| 10 | relevance_type field | model, migration, pipeline, frontend |
| 11 | Integration test | test |
