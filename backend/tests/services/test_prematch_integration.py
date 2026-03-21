"""Integration test: Stage 2.7 pre-matching feeds into Stage 3 deep analysis."""
import pytest
import json
from unittest.mock import AsyncMock

from app.analyzers.stage2_7_prematch import ProfilePreMatcher
from app.analyzers.stage3_deep_analysis import DeepAnalyzer
from app.analyzers.stage2_cluster import OpportunityCluster


def _cluster(title):
    return OpportunityCluster(
        title=title,
        summary=f"About {title}",
        post_indices=[0],
        posts=[{
            "source_id": "x",
            "title": title,
            "content": "Users are frustrated with this",
            "url": "https://example.com",
            "score": 10,
            "num_comments": 5,
            "source": "reddit",
            "community": "r/test",
        }],
    )


@pytest.mark.anyio
async def test_prematch_feeds_into_stage3():
    """PreMatcher results should influence Stage 3 prompts and scores."""
    mock_llm = AsyncMock()

    # Call 1: prematch (fast model)
    prematch_response = json.dumps({
        "matches": {
            "1": {
                "relevance_type": "core_match",
                "match_score": 8.0,
                "matched_fact_ids": ["abc12345"],
                "connection": "Python backend skills directly applicable",
                "analysis_angle": "From API design perspective"
            }
        }
    })
    # Call 2: deep analysis (standard model)
    deep_response = json.dumps({
        "title": "API Monitor",
        "one_liner": "Monitor your APIs",
        "signal_hook": "Multiple devs complaining about API monitoring",
        "tldr": {"pain": "p", "competition": "c", "feasibility": "f", "monetization": "m"},
        "category": "devtools",
        "pain_description": "APIs break silently",
        "user_voices": [],
        "pain_frequency": "daily",
        "pain_severity": "painful",
        "demand_evidence": {"post_count": 5, "total_upvotes": 100, "total_comments": 20, "growth_trend": "growing"},
        "target_user": "Backend developers",
        "market_size_hint": "Large",
        "willingness_to_pay": "Yes",
        "competitors": [],
        "competitive_landscape": "has_gaps",
        "moat_possibility": "Integration depth",
        "technical_complexity": "medium",
        "suggested_approach": "Python + FastAPI",
        "mvp_scope": "Basic monitoring",
        "estimated_effort": "one_two_weeks",
        "key_risks": "Crowded market",
        "monetization_model": "freemium",
        "pricing_reference": "$10-20/mo",
        "revenue_potential": "$2k MRR",
        "pain_score": 7.0,
        "market_score": 6.0,
        "feasibility_score": 8.0,
        "competition_score": 6.0,
        "preference_match_score": 5.0,  # This should be OVERRIDDEN by prematch's 8.0
        "preference_match_reason": "LLM guess",
        "matched_fact_ids": ["wrong_id"],  # Should be overridden
        "overall_score": 50.0,  # Should be recalculated
        "verdict": "worth_considering",
    })
    mock_llm.analyze.side_effect = [prematch_response, deep_response]

    # Execute prematch
    matcher = ProfilePreMatcher(llm=mock_llm)
    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_cluster("API Monitoring Tool")]
    profile = "## Skills & Tech Stack\n[abc12345] Proficient in Python and FastAPI (3 evidence, recent)"

    prematch_results = await matcher.prematch(clusters, profile)

    # Verify prematch output
    assert len(prematch_results) == 1
    assert prematch_results[0].relevance_type == "core_match"
    assert prematch_results[0].match_score == 8.0
    assert prematch_results[0].matched_fact_ids == ["abc12345"]

    # Execute Stage 3 with directive from prematch
    directive = {
        "relevance_type": prematch_results[0].relevance_type,
        "match_score": prematch_results[0].match_score,
        "connection": prematch_results[0].connection,
        "analysis_angle": prematch_results[0].analysis_angle,
    }
    result = await analyzer.analyze_cluster(
        clusters[0],
        preference_profile=profile,
        personalization_directive=directive,
    )

    # 1. preference_match_score should be overridden to prematch value
    assert result["preference_match_score"] == 8.0, \
        f"Expected 8.0 from prematch, got {result['preference_match_score']}"

    # 2. overall_score should use new weights with prematch score
    # Pain(30%)*7 + Market(20%)*6 + Feasibility(15%)*8 + Competition(15%)*6 + Preference(20%)*8
    # = 21 + 12 + 12 + 9 + 16 = 70.0
    expected_score = round(7.0 * 3 + 6.0 * 2 + 8.0 * 1.5 + 6.0 * 1.5 + 8.0 * 2, 1)
    assert result["overall_score"] == expected_score, \
        f"Expected {expected_score}, got {result['overall_score']}"

    # 3. Personalization directive should appear in Stage 3 prompt
    stage3_call = mock_llm.analyze.call_args_list[1]
    stage3_prompt = stage3_call[1]["prompt"]
    assert "From API design perspective" in stage3_prompt
    assert "core_match" in stage3_prompt
    assert "Python backend skills" in stage3_prompt

    # 4. Both prematch and Stage 3 should use standard model
    prematch_call = mock_llm.analyze.call_args_list[0]
    assert prematch_call[1]["model"] == "standard"
    assert stage3_call[1]["model"] == "standard"


@pytest.mark.anyio
async def test_prematch_empty_profile_skips_to_defaults():
    """When profile is empty, prematch returns defaults and Stage 3 works normally."""
    mock_llm = AsyncMock()

    # Only 1 LLM call expected (deep analysis, no prematch)
    deep_response = json.dumps({
        "title": "Some Tool",
        "one_liner": "A tool",
        "signal_hook": "Signal",
        "tldr": {"pain": "p", "competition": "c", "feasibility": "f", "monetization": "m"},
        "category": "devtools",
        "pain_description": "Pain",
        "user_voices": [],
        "pain_frequency": "weekly",
        "pain_severity": "annoying",
        "demand_evidence": {"post_count": 3, "total_upvotes": 50, "total_comments": 10, "growth_trend": "stable"},
        "target_user": "Devs",
        "market_size_hint": "Small",
        "willingness_to_pay": "Maybe",
        "competitors": [],
        "competitive_landscape": "blue_ocean",
        "moat_possibility": "None",
        "technical_complexity": "low",
        "suggested_approach": "Simple",
        "mvp_scope": "Basic",
        "estimated_effort": "days",
        "key_risks": "None",
        "monetization_model": "freemium",
        "pricing_reference": "$5/mo",
        "revenue_potential": "$500 MRR",
        "pain_score": 5.0,
        "market_score": 4.0,
        "feasibility_score": 9.0,
        "competition_score": 8.0,
        "preference_match_score": 5.0,
        "overall_score": 50.0,
        "verdict": "watch",
    })
    mock_llm.analyze.return_value = deep_response

    matcher = ProfilePreMatcher(llm=mock_llm)
    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_cluster("Some Tool")]

    # Empty profile -> prematch returns defaults without calling LLM
    prematch_results = await matcher.prematch(clusters, "")
    assert prematch_results[0].relevance_type == "discovery"
    assert prematch_results[0].match_score == 5.0

    # Stage 3 without directive (no prematch ran the LLM)
    result = await analyzer.analyze_cluster(clusters[0])

    # LLM should only have been called once (deep analysis), not for prematch
    assert mock_llm.analyze.call_count == 1
    assert result["title"] == "Some Tool"


@pytest.mark.anyio
async def test_prematch_failure_degrades_gracefully():
    """When prematch LLM fails, Stage 3 should still work with default scores."""
    mock_llm = AsyncMock()

    # Call 1: prematch fails
    # Call 2: deep analysis succeeds
    deep_response = json.dumps({
        "title": "Tool X",
        "one_liner": "X",
        "signal_hook": "Signal",
        "tldr": {"pain": "p", "competition": "c", "feasibility": "f", "monetization": "m"},
        "category": "devtools",
        "pain_description": "Pain",
        "user_voices": [],
        "pain_frequency": "daily",
        "pain_severity": "painful",
        "demand_evidence": {"post_count": 5, "total_upvotes": 100, "total_comments": 20, "growth_trend": "growing"},
        "target_user": "Devs",
        "market_size_hint": "Medium",
        "willingness_to_pay": "Yes",
        "competitors": [],
        "competitive_landscape": "has_gaps",
        "moat_possibility": "Brand",
        "technical_complexity": "medium",
        "suggested_approach": "Standard",
        "mvp_scope": "Basic",
        "estimated_effort": "one_two_weeks",
        "key_risks": "None",
        "monetization_model": "subscription",
        "pricing_reference": "$15/mo",
        "revenue_potential": "$3k MRR",
        "pain_score": 7.0,
        "market_score": 6.0,
        "feasibility_score": 7.0,
        "competition_score": 6.0,
        "preference_match_score": 5.0,
        "overall_score": 60.0,
        "verdict": "worth_considering",
    })
    mock_llm.analyze.side_effect = [Exception("LLM timeout"), deep_response]

    matcher = ProfilePreMatcher(llm=mock_llm)
    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_cluster("Tool X")]
    profile = "## Skills\n[abc12345] Knows Python"

    # Prematch fails gracefully
    prematch_results = await matcher.prematch(clusters, profile)
    assert prematch_results[0].relevance_type == "discovery"
    assert prematch_results[0].match_score == 5.0

    # Stage 3 still works (no directive, uses LLM's own score)
    result = await analyzer.analyze_cluster(clusters[0], preference_profile=profile)
    assert result["title"] == "Tool X"
    # Without directive, pref score from LLM's response (5.0) is used
    assert result["preference_match_score"] == 5.0
