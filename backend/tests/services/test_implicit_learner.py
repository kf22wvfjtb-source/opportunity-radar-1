"""
Tests for the ImplicitLearner service:
- Real-time reinforcement path (rule-based, no LLM)
- Batch behavior analysis path (LLM-powered)
"""

import uuid
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest


TEST_USER_ID = uuid.uuid4()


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
        for j in range(10 - i):
            rows.append(
                (MagicMock(action="view", id=uuid.uuid4()), cat, f"Opp_{i}_{j}")
            )

    summary, ids = ImplicitLearner.aggregate_interactions(rows)
    cat_lines = [l for l in summary.split("\n") if l.startswith("- ") and "→" in l]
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
    fact_repo.get_active_facts.return_value = [_make_fact("Likes developer tools")]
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
async def test_batch_analyze_uses_language_in_system_prompt():
    """Batch analysis should include language instruction in LLM system prompt."""
    from app.services.implicit_learner import ImplicitLearner

    interaction_repo = AsyncMock()
    rows = [
        (MagicMock(action="view", id=uuid.uuid4()), "AI Tools", "Bot A"),
    ]
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = rows

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = []
    fact_repo.count_active.return_value = 0

    llm = AsyncMock()
    llm.analyze.return_value = json.dumps({
        "new_facts": [], "reinforce_indices": [], "contradict_indices": [],
    })

    learner = ImplicitLearner(llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo)

    # Chinese
    await learner.batch_analyze(TEST_USER_ID, language="zh")
    zh_system = llm.analyze.call_args[1]["system_prompt"]
    assert "中文" in zh_system

    llm.reset_mock()
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = [
        (MagicMock(action="view", id=uuid.uuid4()), "AI Tools", "Bot A"),
    ]

    # English
    await learner.batch_analyze(TEST_USER_ID, language="en")
    en_system = llm.analyze.call_args[1]["system_prompt"]
    assert "English" in en_system
    assert "中文" not in en_system


@pytest.mark.anyio
async def test_batch_analyze_skips_if_no_unprocessed():
    """Batch analysis should do nothing if there are no unprocessed interactions."""
    from app.services.implicit_learner import ImplicitLearner

    interaction_repo = AsyncMock()
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = []

    learner = ImplicitLearner(llm=AsyncMock(), fact_repo=AsyncMock(), interaction_repo=interaction_repo)
    await learner.batch_analyze(TEST_USER_ID)

    learner.llm.analyze.assert_not_called()


@pytest.mark.anyio
async def test_batch_analyze_triggers_consolidation_when_over_threshold():
    """After batch analysis, if fact count > 10, consolidation should be triggered."""
    from app.services.implicit_learner import ImplicitLearner

    interaction_repo = AsyncMock()
    rows = [(MagicMock(action="view", id=uuid.uuid4()), "AI", "Bot")]
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = rows

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = []
    fact_repo.count_active.return_value = 12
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

    consolidator.consolidate.assert_called_once_with(TEST_USER_ID, language="zh")


@pytest.mark.anyio
async def test_batch_analyze_caps_new_facts_at_3():
    """Batch analysis should create at most 3 new facts."""
    from app.services.implicit_learner import ImplicitLearner

    interaction_repo = AsyncMock()
    rows = [(MagicMock(action="view", id=uuid.uuid4()), "AI", "Bot")]
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = rows

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = []
    fact_repo.count_active.return_value = 3
    fact_repo.create.return_value = _make_fact()

    llm = AsyncMock()
    llm.analyze.return_value = json.dumps({
        "new_facts": [{"fact": f"Fact {i}", "category": "interest"} for i in range(5)],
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
    rows = [(MagicMock(action="view", id=uuid.uuid4()), "AI", "Bot")]
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = rows

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = []

    llm = AsyncMock()
    llm.analyze.side_effect = Exception("LLM timeout")

    learner = ImplicitLearner(llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo)
    await learner.batch_analyze(TEST_USER_ID)

    interaction_repo.mark_processed_for_learning.assert_not_called()
