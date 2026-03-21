import pytest
import json
from unittest.mock import AsyncMock
from app.analyzers.stage3_research import MarketResearcher

MOCK_RESEARCH = {
    "competitors": [{"name": "Jenkins", "url": "https://jenkins.io", "description": "CI server",
                     "pricing": "Open Source", "strengths": "Extensible", "weaknesses": "Complex setup",
                     "source": "mentioned_in_posts", "confidence": "high"}],
    "open_source_options": [{"name": "Dagger", "url": "https://dagger.io", "description": "CI toolkit"}],
    "pricing_landscape": "CI tools range from free to $50-200/mo",
    "market_context": "CI/CD market is mature but shifting toward container-native solutions",
    "timing_signals": {"recent_developments": "Dagger raised $30M", "technology_enablers": "Container-native CI",
                       "market_readiness": "growing"},
    "monetization_evidence": {"paying_user_signals": "Teams pay $50-200/mo", "common_business_models": "freemium SaaS",
                              "price_sensitivity": "medium"},
    "research_notes": ""
}

MOCK_EVIDENCE = {
    "mentioned_tools": [{"name": "Jenkins", "sentiment": "negative", "mentioned_in": [0], "what_users_say": "Too slow"}],
    "urls_shared": [],
    "pain_points": [], "user_quotes": [], "pay_signals": [], "workarounds": [],
    "target_user_hints": [], "solution_requests": [], "scale_indicators": [], "use_cases": [],
}

@pytest.mark.asyncio
async def test_research_basic_tier():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_RESEARCH)
    researcher = MarketResearcher(llm=llm)
    result = await researcher.research("CI/CD Optimization", "Faster CI tools needed", MOCK_EVIDENCE, is_deep=False)
    assert len(result["competitors"]) >= 1
    # Verify enable_search was passed
    call_kwargs = llm.analyze.call_args[1]
    assert call_kwargs.get("enable_search") is True

@pytest.mark.asyncio
async def test_research_deep_tier_different_prompt():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_RESEARCH)
    researcher = MarketResearcher(llm=llm)
    await researcher.research("CI/CD", "summary", MOCK_EVIDENCE, is_deep=False)
    basic_prompt = llm.analyze.call_args[1].get("prompt") or llm.analyze.call_args[0][0]
    llm.reset_mock()
    await researcher.research("CI/CD", "summary", MOCK_EVIDENCE, is_deep=True)
    deep_prompt = llm.analyze.call_args[1].get("prompt") or llm.analyze.call_args[0][0]
    # Deep prompt should be longer (more tasks)
    assert len(deep_prompt) > len(basic_prompt)

@pytest.mark.asyncio
async def test_research_fallback_on_error():
    llm = AsyncMock()
    llm.analyze.side_effect = Exception("Web search failed")
    researcher = MarketResearcher(llm=llm)
    result = await researcher.research("Test", "summary", MOCK_EVIDENCE, is_deep=False)
    assert result["competitors"] == []
    assert result["timing_signals"]["recent_developments"] == "None found"

@pytest.mark.asyncio
async def test_research_all_with_tiers():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_RESEARCH)
    researcher = MarketResearcher(llm=llm)
    clusters_info = [
        {"title": f"Cluster {i}", "summary": "s", "evidence": MOCK_EVIDENCE, "is_deep": i < 2}
        for i in range(5)
    ]
    results = await researcher.research_all(clusters_info)
    assert len(results) == 5

@pytest.mark.asyncio
async def test_research_empty_evidence():
    """When evidence has no tools or URLs, prompt should say 'None mentioned'."""
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_RESEARCH)
    researcher = MarketResearcher(llm=llm)
    empty_evidence = {
        "mentioned_tools": [], "urls_shared": [],
        "pain_points": [], "user_quotes": [], "pay_signals": [], "workarounds": [],
        "target_user_hints": [], "solution_requests": [], "scale_indicators": [], "use_cases": [],
    }
    await researcher.research("Test", "summary", empty_evidence, is_deep=False)
    prompt = llm.analyze.call_args[1].get("prompt") or llm.analyze.call_args[0][0]
    assert "None mentioned" in prompt or "none" in prompt.lower()
