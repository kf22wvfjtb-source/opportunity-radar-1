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
    3. User accumulates interactions → batch analysis triggered
    4. Batch produces 1 new fact + reinforces existing → consolidation check runs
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


@pytest.mark.anyio
async def test_batch_with_consolidation_trigger():
    """
    Scenario: batch analysis creates facts, pushing total over 10 → consolidation fires.
    """
    from app.services.implicit_learner import ImplicitLearner

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = [_make_fact(f"Fact {i}") for i in range(9)]
    fact_repo.count_active.return_value = 12  # After new facts are created
    fact_repo.create.return_value = _make_fact("New fact from batch")

    interaction_repo = AsyncMock()
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = [
        (MagicMock(action="view", id=uuid.uuid4()), "DevTools", "Tool A"),
        (MagicMock(action="dwell", id=uuid.uuid4()), "DevTools", "Tool A"),
        (MagicMock(action="click_source", id=uuid.uuid4()), "DevTools", "Tool B"),
    ]

    llm = AsyncMock()
    llm.analyze.return_value = json.dumps({
        "new_facts": [
            {"fact": "Interested in developer tooling", "category": "interest"},
            {"fact": "Prefers CLI-first tools", "category": "interest"},
        ],
        "reinforce_indices": [],
        "contradict_indices": [],
    })

    consolidator = AsyncMock()

    learner = ImplicitLearner(
        llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo,
        consolidator=consolidator,
    )
    result = await learner.batch_analyze(TEST_USER_ID)

    assert len(result) == 2
    assert fact_repo.create.call_count == 2
    consolidator.consolidate.assert_called_once_with(TEST_USER_ID, language="zh")
    interaction_repo.mark_processed_for_learning.assert_called_once()


@pytest.mark.anyio
async def test_mixed_categories_in_batch():
    """
    Scenario: interactions span multiple categories with different signals.
    Verify aggregation handles mixed positive/negative signals correctly.
    """
    from app.services.implicit_learner import ImplicitLearner

    fact_repo = AsyncMock()
    fact_repo.get_active_facts.return_value = [
        _make_fact("Interested in AI tools"),
        _make_fact("Avoids crypto projects", category="exclusion"),
    ]
    fact_repo.count_active.return_value = 4
    fact_repo.create.return_value = _make_fact("New insight")

    interaction_repo = AsyncMock()
    interaction_repo.get_unprocessed_with_opportunity_context.return_value = [
        (MagicMock(action="view", id=uuid.uuid4()), "AI Tools", "AI Bot"),
        (MagicMock(action="dwell", id=uuid.uuid4()), "AI Tools", "AI Bot"),
        (MagicMock(action="click_source", id=uuid.uuid4()), "AI Tools", "AI Assistant"),
        (MagicMock(action="view", id=uuid.uuid4()), "Crypto", "Token Tracker"),
        (MagicMock(action="dismiss", id=uuid.uuid4(), metadata_={"dismiss_reason": "not_interested"}), "Crypto", "Token Tracker"),
    ]

    llm = AsyncMock()
    llm.analyze.return_value = json.dumps({
        "new_facts": [{"fact": "Strong interest in AI assistants", "category": "interest"}],
        "reinforce_indices": [0],
        "contradict_indices": [],
    })

    learner = ImplicitLearner(
        llm=llm, fact_repo=fact_repo, interaction_repo=interaction_repo,
    )
    result = await learner.batch_analyze(TEST_USER_ID)

    # Verify the prompt contains both categories
    prompt = llm.analyze.call_args[1]["prompt"]
    assert "AI Tools" in prompt
    assert "Crypto" in prompt
    assert "not_interested" in prompt

    assert len(result) == 1
    fact_repo.reinforce.assert_called_once()  # Index 0 reinforced
