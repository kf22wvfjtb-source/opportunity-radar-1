import uuid
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_user_id
from app.models.database import get_db
from app.api.deps import (
    get_opportunity_repo,
    get_report_repo,
    get_source_repo,
    get_preference_repo,
    get_feedback_repo,
    get_fact_repo,
    get_opportunity_link_repo,
)

TEST_USER_ID = uuid.uuid4()


def _make_opportunity(**overrides):
    """Create a mock Opportunity object with realistic defaults."""
    opp = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "title": "Test Opportunity",
        "one_liner": "A short description",
        "category": "SaaS",
        "pain_description": "Users struggle with X",
        "user_voices": [{"quote": "I hate X", "source": "reddit"}],
        "pain_frequency": "daily",
        "pain_severity": "high",
        "demand_evidence": {"signal": "strong"},
        "target_user": "Small business owners",
        "market_size_hint": "Large TAM",
        "willingness_to_pay": "Medium-high",
        "competitors": [{"name": "CompetitorA"}],
        "competitive_landscape": "fragmented",
        "moat_possibility": "Network effects",
        "technical_complexity": "medium",
        "suggested_approach": "Build MVP with FastAPI",
        "mvp_scope": "Core feature only",
        "estimated_effort": "2-4 weeks",
        "key_risks": "Market adoption",
        "monetization_model": "SaaS subscription",
        "monetization_strategy": None,
        "pricing_reference": "$29/mo",
        "revenue_potential": "$100k ARR",
        "pain_score": 8.0,
        "market_score": 7.5,
        "feasibility_score": 8.5,
        "competition_score": 6.0,
        "timing_score": None,
        "monetization_score": None,
        "preference_match_score": 7.0,
        "preference_match_reason": None,
        "scoring_reasoning": None,
        "confidence_level": None,
        "action_plan": None,
        "barriers": None,
        "differentiation_angle": None,
        "market_assessment": None,
        "relevance_type": None,
        "matched_fact_ids": None,
        "data_signals": None,
        "signal_hook": None,
        "tldr": None,
        "overall_score": 7.4,
        "verdict": "Worth pursuing",
        "pain_type": None,
        "first_seen_at": None,
        "last_seen_at": None,
        "occurrence_count": 1,
        "trend_direction": None,
        "source_platforms": None,
        "cross_platform_count": 1,
        "status": "new",
        "source_posts": [{"url": "https://reddit.com/r/SaaS/123"}],
        "analyzed_at": datetime(2026, 2, 27, 12, 0, 0, tzinfo=timezone.utc),
        "created_at": datetime(2026, 2, 27, 12, 0, 0, tzinfo=timezone.utc),
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(opp, k, v)
    return opp


def _make_report(**overrides):
    """Create a mock DailyReport object with realistic defaults."""
    report = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "report_date": date(2026, 2, 27),
        "briefing": "Today we found 5 interesting opportunities.",
        "high_priority_ids": [str(uuid.uuid4())],
        "notable_ids": [str(uuid.uuid4())],
        "low_priority_ids": [],
        "stats": {"opportunities": 5},
        "source_breakdown": {"reddit": 50, "hn": 50},
        "funnel_stats": {"total_posts": 100, "stage1_passed": 20, "clusters_formed": 5, "opportunities": 5, "platform_count": 2},
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(report, k, v)
    return report


def _make_source(**overrides):
    """Create a mock Source object."""
    source = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "platform": "reddit",
        "name": "r/SaaS",
        "identifier": "SaaS",
        "tier": 1,
        "is_active": True,
        "config": None,
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(source, k, v)
    return source


def _make_preference(**overrides):
    """Create a mock UserPreferenceProfile object."""
    pref = MagicMock()
    defaults = {
        "user_stated_profile": "I build SaaS tools",
        "learned_profile": "Prefers developer tools",
        "merged_profile": "SaaS and developer tools builder",
        "category_weights": {"SaaS": 1.5},
        "keyword_affinities": {"api": 0.8},
        "anti_patterns": {"crypto": -1.0},
        "narrative_summary": "You are a SaaS developer focused on B2B tools.",
        "narrative_generated_at": datetime(2026, 3, 1, 10, 0, 0, tzinfo=timezone.utc),
        "version": 3,
        "sample_size": 25,
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(pref, k, v)
    return pref


@pytest.fixture
def mock_opportunity_repo():
    return AsyncMock()


@pytest.fixture
def mock_report_repo():
    return AsyncMock()


@pytest.fixture
def mock_source_repo():
    return AsyncMock()


@pytest.fixture
def mock_preference_repo():
    return AsyncMock()


@pytest.fixture
def mock_feedback_repo():
    return AsyncMock()


@pytest.fixture
def mock_fact_repo():
    repo = AsyncMock()
    repo.get_active_facts.return_value = []
    return repo


@pytest.fixture
def mock_opportunity_link_repo():
    return AsyncMock()


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(
    mock_opportunity_repo,
    mock_report_repo,
    mock_source_repo,
    mock_preference_repo,
    mock_feedback_repo,
    mock_fact_repo,
    mock_opportunity_link_repo,
):
    """Create a test client with all dependency overrides."""
    mock_db = AsyncMock()
    # UserRepo(db).get_by_id() calls: await db.execute(stmt) → result.scalar_one_or_none()
    # scalar_one_or_none is sync, so the result must be a regular MagicMock
    mock_query_result = MagicMock()
    mock_query_result.scalar_one_or_none.return_value = None
    mock_db.execute.return_value = mock_query_result
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_opportunity_repo] = lambda: mock_opportunity_repo
    app.dependency_overrides[get_report_repo] = lambda: mock_report_repo
    app.dependency_overrides[get_source_repo] = lambda: mock_source_repo
    app.dependency_overrides[get_preference_repo] = lambda: mock_preference_repo
    app.dependency_overrides[get_feedback_repo] = lambda: mock_feedback_repo
    app.dependency_overrides[get_fact_repo] = lambda: mock_fact_repo
    app.dependency_overrides[get_opportunity_link_repo] = lambda: mock_opportunity_link_repo

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac

    # Clean up overrides
    app.dependency_overrides.clear()
