"""Shared serialization helpers for API responses."""

from app.models.opportunity import Opportunity


def serialize_opportunity(opp: Opportunity) -> dict:
    """Convert an Opportunity ORM object to a JSON-serializable dict."""
    return {
        "id": str(opp.id),
        "title": opp.title,
        "one_liner": opp.one_liner,
        "category": opp.category,
        # Pain depth
        "pain_description": opp.pain_description,
        "user_voices": opp.user_voices,
        "pain_frequency": opp.pain_frequency,
        "pain_severity": opp.pain_severity,
        # Market judgment
        "demand_evidence": opp.demand_evidence,
        "target_user": opp.target_user,
        "market_size_hint": opp.market_size_hint,
        "willingness_to_pay": opp.willingness_to_pay,
        # Competitors
        "competitors": opp.competitors,
        "competitive_landscape": opp.competitive_landscape,
        "moat_possibility": opp.moat_possibility,
        # Feasibility
        "technical_complexity": opp.technical_complexity,
        "suggested_approach": opp.suggested_approach,
        "mvp_scope": opp.mvp_scope,
        "estimated_effort": opp.estimated_effort,
        "key_risks": opp.key_risks,
        # Monetization
        "monetization_model": opp.monetization_model,
        "monetization_strategy": opp.monetization_strategy,
        "pricing_reference": opp.pricing_reference,
        "revenue_potential": opp.revenue_potential,
        # Scores
        "pain_score": opp.pain_score,
        "market_score": opp.market_score,
        "feasibility_score": opp.feasibility_score,
        "competition_score": opp.competition_score,
        "timing_score": opp.timing_score,
        "monetization_score": opp.monetization_score,
        "preference_match_score": opp.preference_match_score,
        "preference_match_reason": opp.preference_match_reason,
        "scoring_reasoning": opp.scoring_reasoning,
        "confidence_level": opp.confidence_level,
        # Deep analysis fields
        "action_plan": opp.action_plan,
        "barriers": opp.barriers,
        "differentiation_angle": opp.differentiation_angle,
        "market_assessment": opp.market_assessment,
        "relevance_type": opp.relevance_type,
        "matched_fact_ids": [str(fid) for fid in opp.matched_fact_ids] if opp.matched_fact_ids else None,
        "data_signals": opp.data_signals,
        "overall_score": opp.overall_score,
        "verdict": opp.verdict,
        # Briefing fields
        "signal_hook": opp.signal_hook,
        "tldr": opp.tldr,
        # Pain type
        "pain_type": opp.pain_type,
        # Trend tracking
        "first_seen_at": opp.first_seen_at.isoformat() if opp.first_seen_at else None,
        "last_seen_at": opp.last_seen_at.isoformat() if opp.last_seen_at else None,
        "occurrence_count": opp.occurrence_count,
        "trend_direction": opp.trend_direction,
        # Multi-platform
        "source_platforms": opp.source_platforms,
        "cross_platform_count": opp.cross_platform_count,
        # Meta
        "status": opp.status,
        "source_posts": opp.source_posts,
        "analyzed_at": opp.analyzed_at.isoformat() if opp.analyzed_at else None,
        "created_at": opp.created_at.isoformat() if opp.created_at else None,
    }
