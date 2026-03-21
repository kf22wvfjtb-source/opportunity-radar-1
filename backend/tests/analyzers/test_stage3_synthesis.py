"""Tests for Stage 3, Step 3: Deep Synthesizer."""

import json

import pytest
from unittest.mock import AsyncMock

from app.analyzers.stage3_synthesis import DeepSynthesizer
from app.analyzers.stage2_cluster import OpportunityCluster

MOCK_SYNTHESIS = {
    "title": "Fast CI for Microservices",
    "one_liner": "Container-native CI that deploys in seconds",
    "signal_hook": "8 posts across 3 platforms",
    "category": "devtools",
    "tldr": {
        "pain": "CI takes 30+ min",
        "competition": "Jenkins dominant but hated",
        "feasibility": "Buildable on Dagger",
        "timing": "Container CI wave",
        "action": "Build Dagger plugin",
    },
    "pain_description": "Engineers spend 30+ minutes waiting...",
    "pain_frequency": "daily",
    "pain_severity": "painful",
    "target_user": "DevOps engineers at startups",
    "market_assessment": "Growing market, shift to container-native",
    "willingness_to_pay": "Teams pay $50-200/mo",
    "competitive_landscape": "has_gaps",
    "differentiation_angle": "Microservice-specific optimizations",
    "technical_complexity": "medium",
    "suggested_approach": "Dagger plugin + SaaS dashboard",
    "mvp_scope": "Dagger module for parallel builds",
    "estimated_effort": "one_two_weeks",
    "risks": "Dagger adoption still early",
    "barriers": "Users must migrate CI config",
    "action_plan": {
        "bird_in_hand": "DevOps experience and Go skills",
        "affordable_loss": "2 weekends",
        "validation_experiment": "Build minimal Dagger module, share on r/devops",
        "first_move": "Try Dagger SDK today",
    },
    "monetization_model": "freemium",
    "scoring_reasoning": {
        "pain": "Daily blocking pain. Score 7.",
        "market": "3 platforms, 8 posts. Score 6.",
        "competition": "4 competitors, gap in microservices. Score 5.",
        "feasibility": "Dagger SDK available. Score 7.",
        "timing": "Container-native wave. Score 7.",
        "monetization": "Teams pay $50-200/mo. Score 6.",
    },
    "pain_score": 7.0,
    "market_score": 6.0,
    "competition_score": 5.0,
    "feasibility_score": 7.0,
    "timing_score": 7.0,
    "monetization_score": 6.0,
    "verdict": "worth_considering — Strong pain signal with clear technical path",
}


def _make_cluster():
    return OpportunityCluster(
        title="CI/CD Optimization",
        summary="Faster CI tools needed",
        post_indices=[0],
        posts=[
            {
                "title": "Slow CI",
                "content": "30 min waits",
                "source": "reddit",
                "source_id": "r1",
                "score": 50,
                "num_comments": 10,
            }
        ],
    )


def _make_evidence():
    return {
        "pain_points": [
            {
                "severity": "painful",
                "description": "Slow CI",
                "affected_users": "devops",
                "source_posts": [0],
            }
        ],
        "user_quotes": [
            {
                "quote": "I spend 30 min waiting",
                "post_index": 0,
                "speaker_context": "devops",
            }
        ],
        "mentioned_tools": [
            {
                "name": "Jenkins",
                "sentiment": "negative",
                "mentioned_in": [0],
                "what_users_say": "Too slow",
            }
        ],
        "workarounds": ["Manual scripts"],
        "pay_signals": [],
        "target_user_hints": ["DevOps"],
        "solution_requests": ["Faster CI"],
        "urls_shared": [],
        "scale_indicators": [],
        "use_cases": [],
    }


def _make_research():
    return {
        "competitors": [
            {
                "name": "Jenkins",
                "url": "https://jenkins.io",
                "description": "CI server",
                "pricing": "Open Source",
                "strengths": "Extensible",
                "weaknesses": "Complex",
                "source": "mentioned_in_posts",
                "confidence": "high",
            }
        ],
        "open_source_options": [],
        "pricing_landscape": "CI tools $0-200/mo",
        "market_context": "Mature but shifting",
        "timing_signals": {
            "recent_developments": "Dagger raised $30M",
            "technology_enablers": "Containers",
            "market_readiness": "growing",
        },
        "monetization_evidence": {
            "paying_user_signals": "Teams pay $50-200/mo",
            "common_business_models": "freemium",
            "price_sensitivity": "medium",
        },
        "research_notes": "",
    }


def _make_data_signals():
    return {
        "post_count": 8,
        "total_upvotes": 50,
        "total_comments": 10,
        "platform_count": 3,
        "avg_post_age_days": 5.0,
        "pay_signal_count": 0,
        "has_willingness_to_pay": False,
        "max_single_post_score": 50,
    }


@pytest.mark.asyncio
async def test_synthesize_single():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_SYNTHESIS)
    synthesizer = DeepSynthesizer(llm=llm)
    result = await synthesizer.synthesize(
        cluster=_make_cluster(),
        evidence=_make_evidence(),
        research=_make_research(),
        data_signals=_make_data_signals(),
        preference_profile="DevOps engineer with Go skills",
    )
    assert result["title"] == "Fast CI for Microservices"
    assert "pain_score" in result
    assert "overall_score" in result
    assert "confidence_level" in result


@pytest.mark.asyncio
async def test_synthesize_injects_evidence_and_research():
    """user_voices comes from evidence, competitors from research."""
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_SYNTHESIS)
    synthesizer = DeepSynthesizer(llm=llm)
    evidence = _make_evidence()
    research = _make_research()
    result = await synthesizer.synthesize(
        cluster=_make_cluster(),
        evidence=evidence,
        research=research,
        data_signals=_make_data_signals(),
    )
    # user_voices should be injected from evidence, not from LLM
    assert result["user_voices"] == evidence["user_quotes"]
    # competitors should be injected from research, not from LLM
    assert result["competitors"] == research["competitors"]


@pytest.mark.asyncio
async def test_synthesize_validates_scores():
    """Scores are clamped by data anchors."""
    llm = AsyncMock()
    inflated = dict(MOCK_SYNTHESIS)
    inflated["pain_score"] = 10.0  # above anchor range for annoying severity
    llm.analyze.return_value = json.dumps(inflated)
    synthesizer = DeepSynthesizer(llm=llm)
    # With annoying severity, pain anchor is (1,4), so score should be clamped to 5.5 max
    evidence = _make_evidence()
    evidence["pain_points"] = [
        {
            "severity": "annoying",
            "description": "Minor",
            "affected_users": "devs",
            "source_posts": [0],
        }
    ]
    result = await synthesizer.synthesize(
        cluster=_make_cluster(),
        evidence=evidence,
        research=_make_research(),
        data_signals={
            "post_count": 1,
            "total_upvotes": 5,
            "total_comments": 2,
            "platform_count": 1,
            "avg_post_age_days": 20.0,
            "pay_signal_count": 0,
        },
    )
    assert result["pain_score"] < 10.0  # should be clamped


@pytest.mark.asyncio
async def test_synthesize_computes_overall_and_confidence():
    """overall_score and confidence_level are computed in code."""
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_SYNTHESIS)
    synthesizer = DeepSynthesizer(llm=llm)
    result = await synthesizer.synthesize(
        cluster=_make_cluster(),
        evidence=_make_evidence(),
        research=_make_research(),
        data_signals=_make_data_signals(),
        personalization_directive={
            "relevance_type": "core_match",
            "match_score": 7.5,
            "connection": "Direct",
            "analysis_angle": "Focus on DevOps",
        },
    )
    # overall_score should be computed by ScoringAnchors.compute_overall
    assert isinstance(result["overall_score"], float)
    assert result["overall_score"] > 0
    # confidence_level should be computed from anchors
    assert result["confidence_level"] in ("high", "medium", "low")


@pytest.mark.asyncio
async def test_synthesize_fallback_on_error():
    llm = AsyncMock()
    llm.analyze.side_effect = Exception("LLM error")
    synthesizer = DeepSynthesizer(llm=llm)
    result = await synthesizer.synthesize(
        cluster=_make_cluster(),
        evidence=_make_evidence(),
        research=_make_research(),
        data_signals=_make_data_signals(),
    )
    assert result["title"] == "CI/CD Optimization"  # falls back to cluster title
    assert result["pain_score"] == 0.0


def test_synthesis_prompt_requires_fact_quoting():
    """preference_match_reason template must instruct LLM to quote facts with 「」."""
    from app.analyzers.stage3_synthesis import SYNTHESIS_PROMPT, _PREFERENCE_MATCH_TEMPLATE
    assert "preference_match_reason" in SYNTHESIS_PROMPT
    for lang, template in _PREFERENCE_MATCH_TEMPLATE.items():
        assert "「" in template, f"Missing 「 in {lang} template"
        assert "」" in template, f"Missing 」 in {lang} template"


@pytest.mark.asyncio
async def test_synthesize_all():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_SYNTHESIS)
    synthesizer = DeepSynthesizer(llm=llm)
    items = [
        {
            "cluster": _make_cluster(),
            "evidence": _make_evidence(),
            "research": _make_research(),
            "data_signals": _make_data_signals(),
        }
        for _ in range(3)
    ]
    results = await synthesizer.synthesize_all(items)
    assert len(results) == 3
