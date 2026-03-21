# Implicit Behavior Learning Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add dual-track implicit behavior learning — rule-based real-time reinforcement for high-signal actions (click_source/star) and LLM-powered batch analysis for accumulated browse patterns.

**Architecture:** Extend the existing interaction → fact pipeline with two new paths: (1) a lightweight rule engine that reinforces existing facts on click_source/star without LLM, and (2) a batch analyzer that pre-aggregates interaction patterns in code, then sends a compressed summary to LLM for new fact extraction. Both paths feed into the existing FactRepo/FactConsolidator.

**Tech Stack:** FastAPI BackgroundTasks, SQLAlchemy async, Qwen 3.5 Flash (fast tier), asyncio.Lock for per-user concurrency control.

---

### Task 1: Add `learning_processed_at` field to UserInteraction model

**Files:**
- Modify: `backend/src/app/models/user_interaction.py:29` (add field after `created_at`)
- Create: `backend/alembic/versions/xxx_add_learning_processed_at.py`

**Step 1: Add the field to the model**

In `backend/src/app/models/user_interaction.py`, add after line 31 (the `created_at` field):

```python
learning_processed_at: Mapped[datetime | None] = mapped_column(
    TIMESTAMP(timezone=True), nullable=True, index=True
)
```

**Step 2: Generate migration**

Run:
```bash
cd backend && alembic revision --autogenerate -m "add learning_processed_at to user_interactions"
```

**Step 3: Apply migration**

Run:
```bash
cd backend && alembic upgrade head
```

**Step 4: Commit**

```bash
git add backend/src/app/models/user_interaction.py backend/alembic/versions/
git commit -m "feat: add learning_processed_at field to UserInteraction model"
```

---

### Task 2: Add repo methods for learning processing

**Files:**
- Modify: `backend/src/app/repos/interaction_repo.py`
- Test: `backend/tests/repos/test_interaction_repo.py`

**Step 1: Write the failing tests**

Append to `backend/tests/repos/test_interaction_repo.py`:

```python
@pytest.mark.anyio
async def test_count_unprocessed_for_learning():
    """Count interactions where learning_processed_at is NULL."""
    i1 = MagicMock()
    i1.learning_processed_at = None
    i2 = MagicMock()
    i2.learning_processed_at = datetime(2026, 3, 1, tzinfo=timezone.utc)

    mock_result = MagicMock()
    mock_result.scalar_one.return_value = 5

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    count = await repo.count_unprocessed_for_learning(uuid.uuid4())
    assert count == 5
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_unprocessed_for_learning():
    """Fetch interactions where learning_processed_at is NULL, ordered by created_at."""
    interactions = [MagicMock(), MagicMock()]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = interactions

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    result = await repo.get_unprocessed_for_learning(uuid.uuid4())
    assert result == interactions
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_mark_processed_for_learning():
    """Mark interaction IDs as processed by setting learning_processed_at."""
    session = AsyncMock()
    repo = InteractionRepo(session)

    ids = [uuid.uuid4(), uuid.uuid4()]
    await repo.mark_processed_for_learning(ids)

    session.execute.assert_awaited_once()
    session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_get_unprocessed_with_opportunity_context():
    """Fetch unprocessed interactions joined with opportunity category and title."""
    rows = [
        (MagicMock(action="view", opportunity_id=uuid.uuid4(), metadata_=None, id=uuid.uuid4()), "AI Tools", "AI Code Bot"),
        (MagicMock(action="dwell", opportunity_id=uuid.uuid4(), metadata_=None, id=uuid.uuid4()), "SaaS", "Dashboard Builder"),
    ]
    mock_result = MagicMock()
    mock_result.all.return_value = rows

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InteractionRepo(session)

    result = await repo.get_unprocessed_with_opportunity_context(uuid.uuid4())
    assert len(result) == 2
    session.execute.assert_awaited_once()
```

**Step 2: Run tests to verify they fail**

Run:
```bash
cd backend && python -m pytest tests/repos/test_interaction_repo.py -v -k "unprocessed or mark_processed"
```
Expected: FAIL — methods don't exist yet.

**Step 3: Implement the repo methods**

In `backend/src/app/repos/interaction_repo.py`, add these imports at top:

```python
from sqlalchemy import select, func, update
```

Replace the existing `from sqlalchemy import select` line. Then add these methods to the `InteractionRepo` class:

```python
async def count_unprocessed_for_learning(self, user_id: uuid.UUID) -> int:
    """Count interactions not yet processed by the learning system."""
    from sqlalchemy import func
    stmt = (
        select(func.count(UserInteraction.id))
        .where(
            UserInteraction.user_id == user_id,
            UserInteraction.learning_processed_at.is_(None),
        )
    )
    result = await self.session.execute(stmt)
    return result.scalar_one()

async def get_unprocessed_for_learning(
    self, user_id: uuid.UUID
) -> list[UserInteraction]:
    """Fetch interactions not yet processed by the learning system."""
    stmt = (
        select(UserInteraction)
        .where(
            UserInteraction.user_id == user_id,
            UserInteraction.learning_processed_at.is_(None),
        )
        .order_by(UserInteraction.created_at.asc())
    )
    result = await self.session.execute(stmt)
    return list(result.scalars().all())

async def get_unprocessed_with_opportunity_context(
    self, user_id: uuid.UUID
) -> list[tuple]:
    """Fetch unprocessed interactions with opportunity category and title."""
    from app.models.opportunity import Opportunity
    stmt = (
        select(
            UserInteraction,
            Opportunity.category,
            Opportunity.title,
        )
        .join(Opportunity, UserInteraction.opportunity_id == Opportunity.id)
        .where(
            UserInteraction.user_id == user_id,
            UserInteraction.learning_processed_at.is_(None),
        )
        .order_by(UserInteraction.created_at.asc())
    )
    result = await self.session.execute(stmt)
    return result.all()

async def mark_processed_for_learning(
    self, interaction_ids: list[uuid.UUID]
) -> None:
    """Mark interactions as processed by the learning system."""
    if not interaction_ids:
        return
    from datetime import datetime, timezone
    stmt = (
        update(UserInteraction)
        .where(UserInteraction.id.in_(interaction_ids))
        .values(learning_processed_at=datetime.now(timezone.utc))
    )
    await self.session.execute(stmt)
    await self.session.commit()
```

**Step 4: Run tests to verify they pass**

Run:
```bash
cd backend && python -m pytest tests/repos/test_interaction_repo.py -v
```
Expected: ALL PASS.

**Step 5: Commit**

```bash
git add backend/src/app/repos/interaction_repo.py backend/tests/repos/test_interaction_repo.py
git commit -m "feat: add learning-related methods to InteractionRepo"
```

---

### Task 3: Implement the ImplicitLearner service

**Files:**
- Create: `backend/src/app/services/implicit_learner.py`
- Test: `backend/tests/services/test_implicit_learner.py`

**Step 1: Write the failing tests**

Create `backend/tests/services/test_implicit_learner.py`:

```python
"""
Tests for the ImplicitLearner service:
- Real-time reinforcement path (rule-based, no LLM)
- Batch behavior analysis path (LLM-powered)
"""

import uuid
import json
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


TEST_USER_ID = uuid.uuid4()

BATCH_THRESHOLD = 10


def _make_fact(
    fact_text="User prefers developer tools",
    source="learned",
    category="interest",
    evidence_count=1,
):
    f = MagicMock()
    f.id = uuid.uuid4()
    f.user_id = TEST_USER_ID
    f.fact = fact_text
    f.source = source
    f.category = category
    f.evidence_count = evidence_count
    f.contradict_count = 0
    f.last_reinforced_at = datetime.now(timezone.utc)
    f.evidence_refs = []
    f.is_active = True
    return f


# ──────────────────────────────────────────────
# Real-time reinforcement tests
# ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_reinforce_on_click_source_matches_category():
    """click_source should reinforce existing fact matching the opportunity category."""
    from app.services.implicit_learner import ImplicitLearner

    fact = _make_fact("Interested in AI developer tools", category="interest")
    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = [fact]

    learner = ImplicitLearner(
        llm=AsyncMock(), fact_repo=fact_repo, interaction_repo=AsyncMock()
    )
    await learner.reinforce_from_action(
        user_id=TEST_USER_ID,
        opportunity_category="AI developer tools",
        opportunity_title="AI Code Bot",
        action="click_source",
    )

    fact_repo.reinforce.assert_called_once()
    call_args = fact_repo.reinforce.call_args
    assert call_args[0][0] == fact.id
    assert call_args[1]["new_ref"]["action"] == "click_source"


@pytest.mark.anyio
async def test_reinforce_no_match_does_nothing():
    """If no existing fact matches the category, no reinforcement happens."""
    from app.services.implicit_learner import ImplicitLearner

    fact = _make_fact("Interested in blockchain", category="interest")
    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = [fact]

    learner = ImplicitLearner(
        llm=AsyncMock(), fact_repo=fact_repo, interaction_repo=AsyncMock()
    )
    await learner.reinforce_from_action(
        user_id=TEST_USER_ID,
        opportunity_category="AI developer tools",
        opportunity_title="AI Code Bot",
        action="click_source",
    )

    fact_repo.reinforce.assert_not_called()


@pytest.mark.anyio
async def test_reinforce_skips_exclusion_facts():
    """Exclusion facts should not be reinforced by positive actions."""
    from app.services.implicit_learner import ImplicitLearner

    fact = _make_fact("Not interested in AI tools", category="exclusion")
    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = [fact]

    learner = ImplicitLearner(
        llm=AsyncMock(), fact_repo=fact_repo, interaction_repo=AsyncMock()
    )
    await learner.reinforce_from_action(
        user_id=TEST_USER_ID,
        opportunity_category="AI tools",
        opportunity_title="AI Bot",
        action="star",
    )

    fact_repo.reinforce.assert_not_called()


@pytest.mark.anyio
async def test_reinforce_handles_error_gracefully():
    """Errors in reinforcement should not propagate."""
    from app.services.implicit_learner import ImplicitLearner

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.side_effect = Exception("DB error")

    learner = ImplicitLearner(
        llm=AsyncMock(), fact_repo=fact_repo, interaction_repo=AsyncMock()
    )
    # Should not raise
    await learner.reinforce_from_action(
        user_id=TEST_USER_ID,
        opportunity_category="AI",
        opportunity_title="Bot",
        action="click_source",
    )


# ──────────────────────────────────────────────
# Pre-aggregation tests
# ──────────────────────────────────────────────


def test_aggregate_interactions_groups_by_category():
    """Pre-aggregation should group interactions by category with action counts."""
    from app.services.implicit_learner import ImplicitLearner

    rows = [
        (MagicMock(action="view", id=uuid.uuid4()), "AI Tools", "Bot A"),
        (MagicMock(action="dwell", id=uuid.uuid4()), "AI Tools", "Bot A"),
        (MagicMock(action="click_source", id=uuid.uuid4()), "AI Tools", "Bot B"),
        (MagicMock(action="view", id=uuid.uuid4()), "SaaS", "Dashboard"),
        (MagicMock(action="dismiss", id=uuid.uuid4(), metadata_={"dismiss_reason": "not_my_stack"}), "SaaS", "Dashboard"),
    ]

    summary, ids = ImplicitLearner.aggregate_interactions(rows)

    assert "AI Tools" in summary
    assert "SaaS" in summary
    assert len(ids) == 5


def test_aggregate_interactions_empty():
    """Empty interactions should return empty summary."""
    from app.services.implicit_learner import ImplicitLearner

    summary, ids = ImplicitLearner.aggregate_interactions([])
    assert summary == ""
    assert ids == []


def test_aggregate_caps_categories_at_8():
    """Pre-aggregation should only include top 8 categories by interaction count."""
    from app.services.implicit_learner import ImplicitLearner

    rows = []
    for i in range(10):
        cat = f"Category_{i}"
        # Each category gets (10 - i) interactions so they sort deterministically
        for j in range(10 - i):
            rows.append(
                (MagicMock(action="view", id=uuid.uuid4()), cat, f"Opp_{i}_{j}")
            )

    summary, ids = ImplicitLearner.aggregate_interactions(rows)

    # Count category lines in the summary
    cat_lines = [l for l in summary.split("\n") if l.startswith("- ")]
    assert len(cat_lines) <= 8


# ──────────────────────────────────────────────
# Batch analysis tests
# ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_batch_analyze_calls_llm_with_summary():
    """Batch analysis should send pre-aggregated summary + existing facts to LLM."""
    from app.services.implicit_learner import ImplicitLearner

    interaction_repo = AsyncMock()
    rows = [
        (MagicMock(action="view", id=uuid.uuid4()), "AI Tools", "Bot A"),
        (MagicMock(action="dwell", id=uuid.uuid4()), "AI Tools", "Bot A"),
    ]
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = rows

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = [
        _make_fact("Likes developer tools")
    ]
    fact_repo.count_active.return_value = 5
    fact_repo.create.return_value = _make_fact("Interested in AI tools")

    llm = AsyncMock()
    llm.analyze.return_value = json.dumps({
        "new_facts": [{"fact": "Interested in AI tools", "category": "interest"}],
        "reinforce_indices": [0],
        "contradict_indices": [],
    })

    learner = ImplicitLearner(llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo)
    await learner.batch_analyze(TEST_USER_ID)

    llm.analyze.assert_called_once()
    prompt = llm.analyze.call_args[1]["prompt"]
    assert "AI Tools" in prompt
    fact_repo.create.assert_called_once()
    fact_repo.reinforce.assert_called_once()
    interaction_repo.mark_processed_for_learning.assert_called_once()


@pytest.mark.anyio
async def test_batch_analyze_skips_if_no_unprocessed():
    """Batch analysis should do nothing if there are no unprocessed interactions."""
    from app.services.implicit_learner import ImplicitLearner

    interaction_repo = AsyncMock()
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = []

    llm = AsyncMock()
    fact_repo = AsyncMock()

    learner = ImplicitLearner(llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo)
    await learner.batch_analyze(TEST_USER_ID)

    llm.analyze.assert_not_called()


@pytest.mark.anyio
async def test_batch_analyze_triggers_consolidation_when_over_threshold():
    """After batch analysis, if fact count > 10, consolidation should be triggered."""
    from app.services.implicit_learner import ImplicitLearner

    interaction_repo = AsyncMock()
    rows = [
        (MagicMock(action="view", id=uuid.uuid4()), "AI", "Bot"),
    ]
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = rows

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = []
    fact_repo.count_active.return_value = 12  # Over threshold
    fact_repo.create.return_value = _make_fact()

    llm = AsyncMock()
    llm.analyze.return_value = json.dumps({
        "new_facts": [{"fact": "New fact", "category": "interest"}],
        "reinforce_indices": [],
        "contradict_indices": [],
    })

    consolidator = AsyncMock()

    learner = ImplicitLearner(
        llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo,
        consolidator=consolidator,
    )
    await learner.batch_analyze(TEST_USER_ID)

    consolidator.consolidate.assert_called_once_with(TEST_USER_ID)


@pytest.mark.anyio
async def test_batch_analyze_caps_new_facts_at_3():
    """Batch analysis should create at most 3 new facts."""
    from app.services.implicit_learner import ImplicitLearner

    interaction_repo = AsyncMock()
    rows = [
        (MagicMock(action="view", id=uuid.uuid4()), "AI", "Bot"),
    ]
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = rows

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = []
    fact_repo.count_active.return_value = 3
    fact_repo.create.return_value = _make_fact()

    llm = AsyncMock()
    llm.analyze.return_value = json.dumps({
        "new_facts": [
            {"fact": f"Fact {i}", "category": "interest"} for i in range(5)
        ],
        "reinforce_indices": [],
        "contradict_indices": [],
    })

    learner = ImplicitLearner(llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo)
    await learner.batch_analyze(TEST_USER_ID)

    assert fact_repo.create.call_count == 3


@pytest.mark.anyio
async def test_batch_analyze_handles_llm_error():
    """LLM errors should not crash batch analysis; interactions stay unprocessed."""
    from app.services.implicit_learner import ImplicitLearner

    interaction_repo = AsyncMock()
    rows = [
        (MagicMock(action="view", id=uuid.uuid4()), "AI", "Bot"),
    ]
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = rows

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = []

    llm = AsyncMock()
    llm.analyze.side_effect = Exception("LLM timeout")

    learner = ImplicitLearner(llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo)
    await learner.batch_analyze(TEST_USER_ID)

    # Interactions should NOT be marked as processed on error
    interaction_repo.mark_processed_for_learning.assert_not_called()
```

**Step 2: Run tests to verify they fail**

Run:
```bash
cd backend && python -m pytest tests/services/test_implicit_learner.py -v
```
Expected: FAIL — `implicit_learner` module doesn't exist.

**Step 3: Implement the ImplicitLearner service**

Create `backend/src/app/services/implicit_learner.py`:

```python
"""
Dual-track implicit behavior learning system.

Real-time path: rule-based reinforcement of existing facts on high-signal actions
(click_source, star) — no LLM call.

Batch path: pre-aggregates accumulated browsing behavior, sends compressed summary
to LLM for new fact extraction. Triggered when unprocessed interaction count >= threshold.
"""

import uuid
import asyncio
import logging
from collections import defaultdict

from app.llm.json_utils import extract_json
from app.repos.fact_repo import FactRepo
from app.repos.interaction_repo import InteractionRepo

logger = logging.getLogger(__name__)

BATCH_THRESHOLD = 10

# Actions considered "high signal" for real-time reinforcement
HIGH_SIGNAL_ACTIONS = {"click_source", "star"}

BATCH_SYSTEM_PROMPT = (
    "You analyze user browsing behavior patterns to extract preference facts. "
    "Be specific and evidence-based. Each fact should be a single, clear statement."
)

BATCH_PROMPT = """Based on this user's recent browsing behavior, extract preference facts.

## Behavior Summary ({interaction_count} interactions)
{behavior_summary}

## Existing user facts
{existing_facts}

Extract 0-3 NEW facts about this user's preferences. Rules:
- High positive score categories suggest interests
- Dismissed categories (especially with reasons) suggest exclusions
- Dwell + click_source on same opportunity = strong engagement signal
- Do NOT repeat or rephrase existing facts
- Categorize each fact as one of: "interest", "goal", "background", "exclusion"

Also identify which existing facts are supported or contradicted by the behavior.

Respond ONLY with valid JSON:
{{
  "new_facts": [
    {{"fact": "fact text here", "category": "interest"}}
  ],
  "reinforce_indices": [0],
  "contradict_indices": []
}}
"""

# Per-user locks to prevent concurrent batch analysis
_user_locks: dict[uuid.UUID, asyncio.Lock] = {}


def _get_user_lock(user_id: uuid.UUID) -> asyncio.Lock:
    if user_id not in _user_locks:
        _user_locks[user_id] = asyncio.Lock()
    return _user_locks[user_id]


class ImplicitLearner:
    def __init__(
        self,
        llm,
        fact_repo: FactRepo,
        interaction_repo: InteractionRepo,
        consolidator=None,
    ):
        self.llm = llm
        self.fact_repo = fact_repo
        self.interaction_repo = interaction_repo
        self.consolidator = consolidator

    # ─── Real-time path ───────────────────────────

    async def reinforce_from_action(
        self,
        user_id: uuid.UUID,
        opportunity_category: str,
        opportunity_title: str,
        action: str,
    ) -> None:
        """Rule-based reinforcement: reinforce existing facts matching the opportunity category."""
        try:
            if not opportunity_category:
                return

            facts = await self.fact_repo.get_active_facts(user_id)
            category_lower = opportunity_category.lower()

            for fact in facts:
                # Only reinforce interest/goal facts, not exclusions
                if fact.category in ("exclusion",):
                    continue
                if category_lower in fact.fact.lower():
                    ref = {
                        "action": action,
                        "opportunity_title": opportunity_title,
                    }
                    await self.fact_repo.reinforce(fact.id, new_ref=ref)
        except Exception as e:
            logger.warning(f"Real-time reinforcement failed (non-critical): {e}")

    # ─── Batch path ───────────────────────────────

    async def maybe_trigger_batch(self, user_id: uuid.UUID) -> bool:
        """Check if batch threshold is met and trigger analysis if so. Returns True if triggered."""
        try:
            count = await self.interaction_repo.count_unprocessed_for_learning(user_id)
            if count >= BATCH_THRESHOLD:
                lock = _get_user_lock(user_id)
                if lock.locked():
                    return False  # Already running
                asyncio.create_task(self._locked_batch_analyze(user_id))
                return True
        except Exception as e:
            logger.warning(f"Batch trigger check failed (non-critical): {e}")
        return False

    async def _locked_batch_analyze(self, user_id: uuid.UUID) -> None:
        lock = _get_user_lock(user_id)
        async with lock:
            await self.batch_analyze(user_id)

    async def batch_analyze(self, user_id: uuid.UUID) -> list[dict]:
        """Pre-aggregate interactions and send to LLM for fact extraction."""
        try:
            rows = await self.interaction_repo.get_unprocessed_with_opportunity_context(
                user_id
            )
            if not rows:
                return []

            # Step 1: Pre-aggregate
            summary, interaction_ids = self.aggregate_interactions(rows)
            if not summary:
                return []

            # Step 2: LLM analysis
            existing = await self.fact_repo.get_active_facts(user_id)
            existing_text = "\n".join(
                f"[{i}] {f.fact}" for i, f in enumerate(existing)
            ) or "No existing facts yet."

            prompt = BATCH_PROMPT.format(
                interaction_count=len(interaction_ids),
                behavior_summary=summary,
                existing_facts=existing_text,
            )

            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=BATCH_SYSTEM_PROMPT,
            )

            data = extract_json(response)
            if not data:
                # Still mark as processed — bad LLM output shouldn't re-trigger
                await self.interaction_repo.mark_processed_for_learning(interaction_ids)
                return []

            # Step 3: Persist results
            # Reinforce existing facts
            for idx in data.get("reinforce_indices", []):
                if 0 <= idx < len(existing):
                    ref = {"action": "batch_behavior", "opportunity_title": "behavior_pattern"}
                    await self.fact_repo.reinforce(existing[idx].id, new_ref=ref)

            # Add contradictions
            for idx in data.get("contradict_indices", []):
                if 0 <= idx < len(existing):
                    await self.fact_repo.add_contradiction(existing[idx].id)

            # Create new facts (cap at 3)
            new_facts = data.get("new_facts", [])
            created = []
            for item in new_facts[:3]:
                if isinstance(item, dict):
                    fact_text = item.get("fact", "")
                    category = item.get("category")
                    if category not in ("interest", "goal", "background", "exclusion"):
                        category = None
                elif isinstance(item, str):
                    fact_text = item
                    category = None
                else:
                    continue
                if not fact_text:
                    continue
                fact = await self.fact_repo.create(
                    user_id=user_id,
                    fact=fact_text.strip(),
                    source="learned",
                    evidence_refs=[{"action": "batch_behavior"}],
                    category=category,
                )
                created.append({"id": str(fact.id), "fact": fact.fact})

            # Mark interactions as processed
            await self.interaction_repo.mark_processed_for_learning(interaction_ids)

            # Check if consolidation needed
            if self.consolidator:
                count = await self.fact_repo.count_active(user_id)
                if count > 10:
                    await self.consolidator.consolidate(user_id)

            return created

        except Exception as e:
            logger.warning(f"Batch behavior analysis failed (non-critical): {e}")
            return []

    # ─── Pre-aggregation ──────────────────────────

    @staticmethod
    def aggregate_interactions(rows: list[tuple]) -> tuple[str, list]:
        """
        Pre-aggregate raw interaction rows into a compressed behavior summary.

        Args:
            rows: list of (UserInteraction, category, title) tuples

        Returns:
            (summary_text, interaction_ids) — summary for LLM, IDs to mark processed
        """
        if not rows:
            return "", []

        interaction_ids = []
        # Group by category
        cat_stats: dict[str, dict] = defaultdict(
            lambda: {"views": 0, "dwells": 0, "clicks": 0, "dismisses": 0, "total": 0}
        )
        # Track notable opportunities (by unique title)
        opp_actions: dict[str, dict] = defaultdict(
            lambda: {"actions": [], "category": ""}
        )
        dismiss_reasons: dict[str, list[str]] = defaultdict(list)

        for interaction, category, title in rows:
            interaction_ids.append(interaction.id)
            cat = category or "Unknown"
            cat_stats[cat]["total"] += 1

            if interaction.action == "view":
                cat_stats[cat]["views"] += 1
            elif interaction.action == "dwell":
                cat_stats[cat]["dwells"] += 1
            elif interaction.action == "click_source":
                cat_stats[cat]["clicks"] += 1
            elif interaction.action == "dismiss":
                cat_stats[cat]["dismisses"] += 1
                meta = getattr(interaction, "metadata_", None) or {}
                reason = meta.get("dismiss_reason")
                if reason:
                    dismiss_reasons[cat].append(reason)

            if title:
                opp_actions[title]["actions"].append(interaction.action)
                opp_actions[title]["category"] = cat

        # Sort categories by interaction count, cap at 8
        sorted_cats = sorted(cat_stats.items(), key=lambda x: x[1]["total"], reverse=True)[:8]

        # Build category summary
        weights = InteractionRepo.ACTION_WEIGHTS
        lines = ["Category engagement:"]
        for cat, stats in sorted_cats:
            net = (
                stats["views"] * weights["view"]
                + stats["dwells"] * weights["dwell"]
                + stats["clicks"] * weights["click_source"]
                - stats["dismisses"] * abs(weights["dismiss"])
            )
            parts = []
            if stats["views"]:
                parts.append(f"{stats['views']}v")
            if stats["dwells"]:
                parts.append(f"{stats['dwells']}d")
            if stats["clicks"]:
                parts.append(f"{stats['clicks']}c")
            if stats["dismisses"]:
                parts.append(f"{stats['dismisses']}x")
            reasons = dismiss_reasons.get(cat, [])
            reason_str = f" (reasons: {', '.join(set(reasons))})" if reasons else ""
            lines.append(
                f"- {cat}: {', '.join(parts)} → score {net:+.1f}{reason_str}"
            )

        # Build notable opportunities (top 5 by action count)
        sorted_opps = sorted(
            opp_actions.items(), key=lambda x: len(x[1]["actions"]), reverse=True
        )[:5]

        if sorted_opps:
            lines.append("")
            lines.append("Notable opportunities:")
            for title, info in sorted_opps:
                unique_actions = ", ".join(sorted(set(info["actions"])))
                lines.append(f'- "{title}" ({info["category"]}) — {unique_actions}')

        return "\n".join(lines), interaction_ids
```

**Step 4: Run tests to verify they pass**

Run:
```bash
cd backend && python -m pytest tests/services/test_implicit_learner.py -v
```
Expected: ALL PASS.

**Step 5: Commit**

```bash
git add backend/src/app/services/implicit_learner.py backend/tests/services/test_implicit_learner.py
git commit -m "feat: add ImplicitLearner service with dual-track behavior learning"
```

---

### Task 4: Wire ImplicitLearner into the interactions API

**Files:**
- Modify: `backend/src/app/api/v1/interactions.py`
- Modify: `backend/src/app/api/deps.py`
- Test: `backend/tests/api/test_interactions_api.py` (create if not exists, or append)

**Step 1: Write the failing tests**

Create `backend/tests/api/test_interactions_api.py`:

```python
"""Tests for the interactions API implicit learning integration."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.anyio
async def test_click_source_triggers_realtime_reinforcement():
    """POST /interactions with click_source should trigger background reinforcement."""
    from app.api.v1.interactions import record_interaction, RecordInteractionRequest

    opp_id = uuid.uuid4()
    user_id = uuid.uuid4()

    opp = MagicMock()
    opp.category = "AI Tools"
    opp.title = "AI Bot"

    opp_repo = AsyncMock()
    opp_repo.get_by_id_for_user.return_value = opp

    interaction_repo = AsyncMock()
    interaction_repo.create.return_value = MagicMock(
        id=uuid.uuid4(), action="click_source"
    )
    interaction_repo.count_unprocessed_for_learning.return_value = 3

    bg_tasks = MagicMock()

    body = RecordInteractionRequest(
        opportunity_id=opp_id,
        action="click_source",
        metadata={"source_url": "https://example.com"},
    )

    result = await record_interaction(
        body=body,
        user_id=user_id,
        repo=interaction_repo,
        opportunity_repo=opp_repo,
        background_tasks=bg_tasks,
    )

    assert result["action"] == "click_source"
    # Background task should have been added (at least reinforce task)
    assert bg_tasks.add_task.call_count >= 1


@pytest.mark.anyio
async def test_view_does_not_trigger_realtime_reinforcement():
    """POST /interactions with view should NOT trigger real-time reinforcement."""
    from app.api.v1.interactions import record_interaction, RecordInteractionRequest

    opp = MagicMock()
    opp.category = "AI"
    opp.title = "Bot"

    opp_repo = AsyncMock()
    opp_repo.get_by_id_for_user.return_value = opp

    interaction_repo = AsyncMock()
    interaction_repo.create.return_value = MagicMock(id=uuid.uuid4(), action="view")
    interaction_repo.count_unprocessed_for_learning.return_value = 3

    bg_tasks = MagicMock()

    body = RecordInteractionRequest(
        opportunity_id=uuid.uuid4(), action="view"
    )

    await record_interaction(
        body=body,
        user_id=uuid.uuid4(),
        repo=interaction_repo,
        opportunity_repo=opp_repo,
        background_tasks=bg_tasks,
    )

    # Only batch check should be added, not reinforce
    # The reinforce task should NOT be among the calls
    for call in bg_tasks.add_task.call_args_list:
        func = call[0][0]
        assert "reinforce" not in func.__name__
```

**Step 2: Run tests to verify they fail**

Run:
```bash
cd backend && python -m pytest tests/api/test_interactions_api.py -v
```
Expected: FAIL — `record_interaction` signature doesn't accept `background_tasks`.

**Step 3: Add dependency for ImplicitLearner in deps.py**

In `backend/src/app/api/deps.py`, add at the end:

```python
async def get_implicit_learner(db: AsyncSession = Depends(get_db)):
    from app.llm import get_llm_provider
    from app.repos.interaction_repo import InteractionRepo
    from app.repos.fact_repo import FactRepo
    from app.services.implicit_learner import ImplicitLearner
    from app.services.fact_consolidator import FactConsolidator

    llm = get_llm_provider()
    fact_repo = FactRepo(db)
    interaction_repo = InteractionRepo(db)
    consolidator = FactConsolidator(llm=llm, fact_repo=fact_repo)
    return ImplicitLearner(
        llm=llm,
        fact_repo=fact_repo,
        interaction_repo=interaction_repo,
        consolidator=consolidator,
    )
```

**Step 4: Update the interactions API endpoint**

Replace `backend/src/app/api/v1/interactions.py` with:

```python
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_interaction_repo, get_opportunity_repo
from app.auth import get_current_user_id
from app.repos.interaction_repo import InteractionRepo
from app.repos.opportunity_repo import OpportunityRepo

router = APIRouter(prefix="/interactions", tags=["interactions"])

VALID_ACTIONS = {"view", "dwell", "click_source", "dismiss"}

# Actions that trigger real-time fact reinforcement (no LLM)
HIGH_SIGNAL_ACTIONS = {"click_source", "star"}

# Batch analysis threshold
BATCH_THRESHOLD = 10


class RecordInteractionRequest(BaseModel):
    opportunity_id: uuid.UUID
    action: str  # view, dwell, click_source, dismiss
    metadata: dict | None = None  # {duration_ms, dismiss_reason, source_url}


@router.post("", status_code=201)
async def record_interaction(
    body: RecordInteractionRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: InteractionRepo = Depends(get_interaction_repo),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
    background_tasks: BackgroundTasks = BackgroundTasks(),
):
    if body.action not in VALID_ACTIONS:
        raise HTTPException(400, f"Invalid action. Must be one of: {VALID_ACTIONS}")

    # Verify opportunity belongs to the current user
    opp = await opportunity_repo.get_by_id_for_user(body.opportunity_id, user_id)
    if not opp:
        raise HTTPException(404, "Opportunity not found")

    interaction = await repo.create(
        user_id=user_id,
        opportunity_id=body.opportunity_id,
        action=body.action,
        metadata=body.metadata,
    )

    # ── Implicit learning triggers ──────────────

    # High-signal real-time reinforcement (no LLM)
    if body.action in HIGH_SIGNAL_ACTIONS and opp.category:
        background_tasks.add_task(
            _reinforce_from_action, user_id, opp.category, opp.title, body.action
        )

    # Check if batch threshold met
    background_tasks.add_task(_check_batch_threshold, user_id)

    return {"id": str(interaction.id), "action": interaction.action}


async def _reinforce_from_action(
    user_id: uuid.UUID, category: str, title: str, action: str
) -> None:
    """Background task: reinforce existing facts matching the opportunity category."""
    from app.models.database import async_session_factory
    from app.repos.fact_repo import FactRepo
    from app.repos.interaction_repo import InteractionRepo
    from app.services.implicit_learner import ImplicitLearner
    from app.llm import get_llm_provider

    async with async_session_factory() as session:
        learner = ImplicitLearner(
            llm=get_llm_provider(),
            fact_repo=FactRepo(session),
            interaction_repo=InteractionRepo(session),
        )
        await learner.reinforce_from_action(user_id, category, title, action)


async def _check_batch_threshold(user_id: uuid.UUID) -> None:
    """Background task: check if unprocessed interactions >= threshold and trigger batch."""
    from app.models.database import async_session_factory
    from app.repos.fact_repo import FactRepo
    from app.repos.interaction_repo import InteractionRepo
    from app.services.implicit_learner import ImplicitLearner
    from app.services.fact_consolidator import FactConsolidator
    from app.llm import get_llm_provider

    async with async_session_factory() as session:
        interaction_repo = InteractionRepo(session)
        count = await interaction_repo.count_unprocessed_for_learning(user_id)
        if count < BATCH_THRESHOLD:
            return

        llm = get_llm_provider()
        fact_repo = FactRepo(session)
        consolidator = FactConsolidator(llm=llm, fact_repo=fact_repo)
        learner = ImplicitLearner(
            llm=llm,
            fact_repo=fact_repo,
            interaction_repo=interaction_repo,
            consolidator=consolidator,
        )
        await learner.batch_analyze(user_id)
```

**Step 5: Check if `async_session_factory` exists in database.py**

Read `backend/src/app/models/database.py` and confirm there's an `async_session_factory` or `AsyncSessionLocal` that can be used as a context manager in background tasks. If it doesn't exist, create one. This is needed because background tasks run outside the request lifecycle and need their own DB session.

Look for patterns like:
```python
async_session_factory = async_sessionmaker(engine, class_=AsyncSession)
```

If it uses a different name, update the import in the background task functions above.

**Step 6: Run tests to verify they pass**

Run:
```bash
cd backend && python -m pytest tests/api/test_interactions_api.py -v
```
Expected: ALL PASS.

**Step 7: Commit**

```bash
git add backend/src/app/api/v1/interactions.py backend/src/app/api/deps.py backend/tests/api/test_interactions_api.py
git commit -m "feat: wire ImplicitLearner into interactions API with background tasks"
```

---

### Task 5: Integration test — end-to-end implicit learning flow

**Files:**
- Create: `backend/tests/services/test_implicit_learner_integration.py`

**Step 1: Write the integration test**

```python
"""
Integration test: verify the full implicit learning flow —
real-time reinforcement + batch analysis triggering consolidation.
"""

import uuid
import json
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime, timezone

import pytest


TEST_USER_ID = uuid.uuid4()


def _make_fact(text, category="interest", fact_id=None):
    f = MagicMock()
    f.id = fact_id or uuid.uuid4()
    f.user_id = TEST_USER_ID
    f.fact = text
    f.source = "learned"
    f.category = category
    f.evidence_count = 1
    f.contradict_count = 0
    f.last_reinforced_at = datetime.now(timezone.utc)
    f.evidence_refs = []
    f.is_active = True
    return f


@pytest.mark.anyio
async def test_full_flow_reinforce_then_batch():
    """
    Scenario:
    1. User has existing fact "Interested in AI tools"
    2. User clicks source on an AI opportunity → fact reinforced (real-time)
    3. User accumulates 10 interactions → batch analysis triggered
    4. Batch produces 1 new fact → consolidation check runs
    """
    from app.services.implicit_learner import ImplicitLearner

    existing_fact = _make_fact("Interested in AI tools")

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = [existing_fact]
    fact_repo.count_active.return_value = 5
    fact_repo.create.return_value = _make_fact("Prefers tools with CLI interface")

    interaction_repo = AsyncMock()

    llm = AsyncMock()

    learner = ImplicitLearner(
        llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo
    )

    # Step 1: Real-time reinforce
    await learner.reinforce_from_action(
        user_id=TEST_USER_ID,
        opportunity_category="AI tools",
        opportunity_title="AI Code Bot",
        action="click_source",
    )
    fact_repo.reinforce.assert_called_once_with(
        existing_fact.id,
        new_ref={"action": "click_source", "opportunity_title": "AI Code Bot"},
    )

    # Step 2: Batch analysis
    rows = []
    for i in range(10):
        rows.append((
            MagicMock(action="view" if i < 7 else "dwell", id=uuid.uuid4()),
            "AI Tools",
            f"Opp {i}",
        ))
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = rows

    llm.analyze.return_value = json.dumps({
        "new_facts": [{"fact": "Prefers tools with CLI interface", "category": "interest"}],
        "reinforce_indices": [0],
        "contradict_indices": [],
    })

    result = await learner.batch_analyze(TEST_USER_ID)

    assert len(result) == 1
    assert result[0]["fact"] == "Prefers tools with CLI interface"
    interaction_repo.mark_processed_for_learning.assert_called_once()
    # reinforce called again by batch (total: 1 from real-time + 1 from batch)
    assert fact_repo.reinforce.call_count == 2
```

**Step 2: Run tests**

Run:
```bash
cd backend && python -m pytest tests/services/test_implicit_learner_integration.py -v
```
Expected: ALL PASS.

**Step 3: Run ALL tests to verify no regressions**

Run:
```bash
cd backend && python -m pytest tests/ -v --timeout=30
```
Expected: ALL PASS.

**Step 4: Commit**

```bash
git add backend/tests/services/test_implicit_learner_integration.py
git commit -m "test: add integration test for implicit behavior learning flow"
```

---

### Task 6: Final verification and cleanup

**Step 1: Run full test suite**

```bash
cd backend && python -m pytest tests/ -v
```

**Step 2: Verify migration applies cleanly**

```bash
cd backend && alembic downgrade -1 && alembic upgrade head
```

**Step 3: Manual smoke test**

Start the dev server and verify:
1. `POST /api/v1/interactions` with `click_source` action returns 201 (unchanged API contract)
2. Check backend logs for "Real-time reinforcement" or "Batch behavior analysis" messages

```bash
cd backend && uvicorn app.main:app --reload --app-dir src
```

**Step 4: Final commit if any cleanup needed**

```bash
git add -A
git commit -m "chore: cleanup after implicit behavior learning implementation"
```
