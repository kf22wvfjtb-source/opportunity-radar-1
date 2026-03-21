"""
Tests for the fact extraction and consolidation services,
plus the pipeline's fact profile builder.
"""

import uuid
import json
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


TEST_USER_ID = uuid.uuid4()


def _make_fact(
    fact_text="User prefers developer tools",
    source="learned",
    evidence_count=1,
    contradict_count=0,
    days_ago=0,
):
    """Create a mock UserFact."""
    f = MagicMock()
    f.id = uuid.uuid4()
    f.user_id = TEST_USER_ID
    f.fact = fact_text
    f.source = source
    f.evidence_count = evidence_count
    f.contradict_count = contradict_count
    ts = datetime.now(timezone.utc) - timedelta(days=days_ago)
    f.created_at = ts
    f.last_reinforced_at = ts
    f.evidence_refs = []
    f.is_active = True
    return f


# ──────────────────────────────────────────────
# FactExtractor tests
# ──────────────────────────────────────────────


@pytest.fixture
def mock_llm():
    llm = AsyncMock()
    return llm


@pytest.fixture
def mock_fact_repo():
    return AsyncMock()


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_extract_creates_new_facts(mock_llm, mock_fact_repo):
    """When LLM returns new facts, they should be created in the repo."""
    from app.services.fact_extractor import FactExtractor

    mock_fact_repo.get_active_facts.return_value = []
    mock_llm.analyze.return_value = json.dumps({
        "new_facts": ["User is interested in SaaS subscription products"],
        "reinforce_indices": [],
        "contradict_indices": [],
    })

    created_fact = _make_fact("User is interested in SaaS subscription products")
    mock_fact_repo.create.return_value = created_fact

    extractor = FactExtractor(llm=mock_llm, fact_repo=mock_fact_repo)
    result = await extractor.extract_from_feedback(
        user_id=TEST_USER_ID,
        opportunity={"title": "SaaS Builder", "category": "SaaS", "one_liner": "Build SaaS faster"},
        action="interested",
        reason="This looks like a great market",
    )

    assert len(result) == 1
    assert result[0]["fact"] == "User is interested in SaaS subscription products"
    mock_fact_repo.create.assert_called_once()
    call_kwargs = mock_fact_repo.create.call_args[1]
    assert call_kwargs["source"] == "learned"
    assert call_kwargs["user_id"] == TEST_USER_ID


@pytest.mark.anyio
async def test_extract_uses_language_in_system_prompt(mock_llm, mock_fact_repo):
    """FactExtractor should include language instruction in system prompt."""
    from app.services.fact_extractor import FactExtractor

    mock_fact_repo.get_active_facts.return_value = []
    mock_llm.analyze.return_value = json.dumps({
        "new_facts": [], "reinforce_indices": [], "contradict_indices": [],
    })

    extractor = FactExtractor(llm=mock_llm, fact_repo=mock_fact_repo)

    # Chinese
    await extractor.extract_from_feedback(
        user_id=TEST_USER_ID,
        opportunity={"title": "Test"},
        action="interested",
        language="zh",
    )
    zh_system = mock_llm.analyze.call_args[1]["system_prompt"]
    assert "中文" in zh_system

    mock_llm.reset_mock()

    # English
    await extractor.extract_from_feedback(
        user_id=TEST_USER_ID,
        opportunity={"title": "Test"},
        action="interested",
        language="en",
    )
    en_system = mock_llm.analyze.call_args[1]["system_prompt"]
    assert "English" in en_system
    assert "中文" not in en_system


@pytest.mark.anyio
async def test_extract_reinforces_existing_fact(mock_llm, mock_fact_repo):
    """When LLM returns reinforce_indices, the corresponding facts should be reinforced."""
    from app.services.fact_extractor import FactExtractor

    existing = _make_fact("User likes developer tools", evidence_count=3)
    mock_fact_repo.get_active_facts.return_value = [existing]
    mock_llm.analyze.return_value = json.dumps({
        "new_facts": [],
        "reinforce_indices": [0],
        "contradict_indices": [],
    })

    extractor = FactExtractor(llm=mock_llm, fact_repo=mock_fact_repo)
    result = await extractor.extract_from_feedback(
        user_id=TEST_USER_ID,
        opportunity={"title": "CLI Tool", "category": "devtools"},
        action="interested",
    )

    assert len(result) == 0  # No new facts
    mock_fact_repo.reinforce.assert_called_once_with(existing.id, new_ref={
        "action": "interested",
        "opportunity_title": "CLI Tool",
    })


@pytest.mark.anyio
async def test_extract_adds_contradiction(mock_llm, mock_fact_repo):
    """When LLM returns contradict_indices, contradictions should be recorded."""
    from app.services.fact_extractor import FactExtractor

    existing = _make_fact("User is interested in crypto projects")
    mock_fact_repo.get_active_facts.return_value = [existing]
    mock_llm.analyze.return_value = json.dumps({
        "new_facts": ["User avoids crypto-related opportunities"],
        "reinforce_indices": [],
        "contradict_indices": [0],
    })

    created = _make_fact("User avoids crypto-related opportunities")
    mock_fact_repo.create.return_value = created

    extractor = FactExtractor(llm=mock_llm, fact_repo=mock_fact_repo)
    result = await extractor.extract_from_feedback(
        user_id=TEST_USER_ID,
        opportunity={"title": "CryptoTracker", "category": "other"},
        action="dismissed",
        reason="Not interested in crypto",
    )

    assert len(result) == 1
    mock_fact_repo.add_contradiction.assert_called_once_with(existing.id)
    mock_fact_repo.create.assert_called_once()


@pytest.mark.anyio
async def test_extract_caps_at_two_facts(mock_llm, mock_fact_repo):
    """Even if LLM returns more than 2 facts, only 2 should be created."""
    from app.services.fact_extractor import FactExtractor

    mock_fact_repo.get_active_facts.return_value = []
    mock_llm.analyze.return_value = json.dumps({
        "new_facts": ["Fact 1", "Fact 2", "Fact 3", "Fact 4"],
        "reinforce_indices": [],
        "contradict_indices": [],
    })

    mock_fact_repo.create.return_value = _make_fact()

    extractor = FactExtractor(llm=mock_llm, fact_repo=mock_fact_repo)
    await extractor.extract_from_feedback(
        user_id=TEST_USER_ID,
        opportunity={"title": "Tool"},
        action="interested",
    )

    assert mock_fact_repo.create.call_count == 2


@pytest.mark.anyio
async def test_extract_handles_llm_error_gracefully(mock_llm, mock_fact_repo):
    """If LLM fails, extraction returns empty list without raising."""
    from app.services.fact_extractor import FactExtractor

    mock_fact_repo.get_active_facts.return_value = []
    mock_llm.analyze.side_effect = Exception("LLM timeout")

    extractor = FactExtractor(llm=mock_llm, fact_repo=mock_fact_repo)
    result = await extractor.extract_from_feedback(
        user_id=TEST_USER_ID,
        opportunity={"title": "Tool"},
        action="interested",
    )

    assert result == []


# ──────────────────────────────────────────────
# FactConsolidator tests
# ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_consolidator_skips_few_facts(mock_llm, mock_fact_repo):
    """If ≤3 facts, consolidation skips LLM and returns existing."""
    from app.services.fact_consolidator import FactConsolidator

    facts = [_make_fact("Fact A"), _make_fact("Fact B")]
    mock_fact_repo.get_active_facts.return_value = facts

    consolidator = FactConsolidator(llm=mock_llm, fact_repo=mock_fact_repo)
    result = await consolidator.consolidate(TEST_USER_ID)

    assert len(result) == 2
    mock_llm.analyze.assert_not_called()
    mock_fact_repo.replace_all_active.assert_not_called()


@pytest.mark.anyio
async def test_consolidator_uses_language_in_system_prompt(mock_llm, mock_fact_repo):
    """Consolidator should include language instruction in system prompt."""
    from app.services.fact_consolidator import FactConsolidator

    facts = [_make_fact(f"Fact {i}") for i in range(5)]
    mock_fact_repo.get_active_facts.return_value = facts
    mock_llm.analyze.return_value = json.dumps({
        "consolidated_facts": [{"fact": "F", "source": "learned", "evidence_count": 1}]
    })
    mock_fact_repo.replace_all_active.return_value = []

    consolidator = FactConsolidator(llm=mock_llm, fact_repo=mock_fact_repo)

    # Chinese
    await consolidator.consolidate(TEST_USER_ID, language="zh")
    zh_system = mock_llm.analyze.call_args[1]["system_prompt"]
    assert "中文" in zh_system

    mock_llm.reset_mock()
    mock_fact_repo.get_active_facts.return_value = [_make_fact(f"Fact {i}") for i in range(5)]

    # English
    await consolidator.consolidate(TEST_USER_ID, language="en")
    en_system = mock_llm.analyze.call_args[1]["system_prompt"]
    assert "English" in en_system
    assert "中文" not in en_system


@pytest.mark.anyio
async def test_consolidator_merges_facts(mock_llm, mock_fact_repo):
    """With >3 facts, LLM is called and replace_all_active swaps in new facts."""
    from app.services.fact_consolidator import FactConsolidator

    facts = [_make_fact(f"Fact {i}") for i in range(5)]
    mock_fact_repo.get_active_facts.return_value = facts
    mock_llm.analyze.return_value = json.dumps({
        "consolidated_facts": [
            {"fact": "Merged fact A", "source": "learned", "evidence_count": 3},
            {"fact": "Merged fact B", "source": "stated", "evidence_count": 1},
        ]
    })
    mock_fact_repo.replace_all_active.return_value = []

    consolidator = FactConsolidator(llm=mock_llm, fact_repo=mock_fact_repo)
    result = await consolidator.consolidate(TEST_USER_ID, stated_profile="I build SaaS")

    assert len(result) == 2
    assert result[0]["fact"] == "Merged fact A"
    mock_llm.analyze.assert_called_once()
    mock_fact_repo.replace_all_active.assert_called_once()

    # Verify the new facts passed to replace_all_active
    new_facts = mock_fact_repo.replace_all_active.call_args[0][1]
    assert len(new_facts) == 2
    assert new_facts[0]["user_id"] == TEST_USER_ID


@pytest.mark.anyio
async def test_consolidator_caps_at_20_facts(mock_llm, mock_fact_repo):
    """Consolidator should cap output at 20 facts even if LLM returns more."""
    from app.services.fact_consolidator import FactConsolidator

    facts = [_make_fact(f"Fact {i}") for i in range(5)]
    mock_fact_repo.get_active_facts.return_value = facts

    # LLM returns 25 facts
    consolidated = [{"fact": f"C{i}", "source": "learned", "evidence_count": 1} for i in range(25)]
    mock_llm.analyze.return_value = json.dumps({"consolidated_facts": consolidated})
    mock_fact_repo.replace_all_active.return_value = []

    consolidator = FactConsolidator(llm=mock_llm, fact_repo=mock_fact_repo)
    await consolidator.consolidate(TEST_USER_ID)

    new_facts = mock_fact_repo.replace_all_active.call_args[0][1]
    assert len(new_facts) == 20


@pytest.mark.anyio
async def test_consolidator_handles_error_gracefully(mock_llm, mock_fact_repo):
    """If consolidation fails, it returns empty and does not crash."""
    from app.services.fact_consolidator import FactConsolidator

    facts = [_make_fact(f"Fact {i}") for i in range(5)]
    mock_fact_repo.get_active_facts.return_value = facts
    mock_llm.analyze.side_effect = Exception("LLM error")

    consolidator = FactConsolidator(llm=mock_llm, fact_repo=mock_fact_repo)
    result = await consolidator.consolidate(TEST_USER_ID)

    assert result == []
    mock_fact_repo.replace_all_active.assert_not_called()


# ──────────────────────────────────────────────
# Pipeline _build_fact_profile tests
# ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_build_fact_profile_empty():
    """No facts and no stated profile returns empty string and empty map."""
    from app.services.pipeline import AnalysisPipeline

    mock_fact_repo = AsyncMock()
    mock_fact_repo.get_active_facts.return_value = []

    mock_pref_repo = AsyncMock()
    mock_pref_repo.get_current.return_value = None

    pipeline = AnalysisPipeline.__new__(AnalysisPipeline)
    pipeline.fact_repo = mock_fact_repo
    pipeline.preference_repo = mock_pref_repo

    result, fact_id_map = await pipeline._build_fact_profile(TEST_USER_ID)
    assert result == ""
    assert fact_id_map == {}


@pytest.mark.anyio
async def test_build_fact_profile_sorts_by_confidence():
    """Facts should be sorted by confidence score: evidence × recency - contradictions × 2."""
    from app.services.pipeline import AnalysisPipeline

    # High confidence: 5 evidence, recent (0 days ago)
    fact_high = _make_fact("Likes SaaS", evidence_count=5, contradict_count=0, days_ago=0)
    fact_high.category = "interest"
    # Medium confidence: 3 evidence, 15 days ago → recency=0.8, score=3×0.8=2.4
    fact_med = _make_fact("Likes devtools", evidence_count=3, contradict_count=0, days_ago=15)
    fact_med.category = "interest"
    # Low confidence: 2 evidence, 1 contradiction, recent → score=2×1.0 - 1×2 = 0
    fact_low = _make_fact("Likes mobile apps", evidence_count=2, contradict_count=1, days_ago=0)
    fact_low.category = "interest"

    mock_fact_repo = AsyncMock()
    # Return in wrong order to verify sorting
    mock_fact_repo.get_active_facts.return_value = [fact_low, fact_high, fact_med]

    mock_pref_repo = AsyncMock()
    mock_pref_repo.get_current.return_value = None

    pipeline = AnalysisPipeline.__new__(AnalysisPipeline)
    pipeline.fact_repo = mock_fact_repo
    pipeline.preference_repo = mock_pref_repo

    result, fact_id_map = await pipeline._build_fact_profile(TEST_USER_ID)

    # Result has a section heading followed by fact lines
    lines = [l for l in result.strip().split("\n") if l.startswith("[")]
    assert len(lines) == 3
    assert "Likes SaaS" in lines[0]       # highest confidence first
    assert "Likes devtools" in lines[1]    # medium
    assert "Likes mobile apps" in lines[2] # lowest
    # fact_id_map should contain short IDs for all 3 facts
    assert len(fact_id_map) == 3


@pytest.mark.anyio
async def test_build_fact_profile_caps_at_20():
    """Profile should include at most 20 facts."""
    from app.services.pipeline import AnalysisPipeline

    facts = [_make_fact(f"Fact {i}", evidence_count=25-i) for i in range(25)]
    for f in facts:
        f.category = "interest"

    mock_fact_repo = AsyncMock()
    mock_fact_repo.get_active_facts.return_value = facts

    mock_pref_repo = AsyncMock()
    mock_pref_repo.get_current.return_value = None

    pipeline = AnalysisPipeline.__new__(AnalysisPipeline)
    pipeline.fact_repo = mock_fact_repo
    pipeline.preference_repo = mock_pref_repo

    result, fact_id_map = await pipeline._build_fact_profile(TEST_USER_ID)

    # Filter to just fact lines (starting with [) to exclude section headings
    fact_lines = [l for l in result.strip().split("\n") if l.startswith("[")]
    assert len(fact_lines) == 20
    assert len(fact_id_map) == 20


@pytest.mark.anyio
async def test_build_fact_profile_fallback_without_fact_repo():
    """Without fact_repo, falls back to old merged_profile preference system."""
    from app.services.pipeline import AnalysisPipeline

    mock_pref_repo = AsyncMock()
    pref = MagicMock()
    pref.merged_profile = "Old profile: likes SaaS"
    mock_pref_repo.get_current.return_value = pref

    pipeline = AnalysisPipeline.__new__(AnalysisPipeline)
    pipeline.fact_repo = None
    pipeline.preference_repo = mock_pref_repo

    result, fact_id_map = await pipeline._build_fact_profile(TEST_USER_ID)
    assert result == "Old profile: likes SaaS"
    assert fact_id_map == {}
