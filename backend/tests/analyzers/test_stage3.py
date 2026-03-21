import pytest
import json
from unittest.mock import AsyncMock
from app.analyzers.stage3_deep_analysis import DeepAnalyzer, STAGE3_SYSTEM_PROMPT, STAGE3_PROMPT, _PREFERENCE_MATCH_TEMPLATE, _PAIN_STYLE_GUIDE
from app.analyzers.stage2_cluster import OpportunityCluster


def test_deep_analysis_prompt_requires_fact_quoting():
    """preference_match_reason template must instruct LLM to quote facts with 「」."""
    assert "preference_match_reason" in STAGE3_PROMPT
    for lang, template in _PREFERENCE_MATCH_TEMPLATE.items():
        assert "「" in template, f"Missing 「 in {lang} template"
        assert "」" in template, f"Missing 」 in {lang} template"


def test_preference_match_template_language_content():
    """Chinese template uses Chinese, English template uses English."""
    zh = _PREFERENCE_MATCH_TEMPLATE["zh"]
    en = _PREFERENCE_MATCH_TEMPLATE["en"]
    assert "因为你" in zh
    assert "Because you" in en
    assert "Because you" not in zh
    assert "因为你" not in en


def _make_cluster(title="Test Opportunity", posts=None):
    if posts is None:
        posts = [
            {
                "source_id": "t3_abc",
                "title": "Frustrated with tool X",
                "content": "This tool is terrible because...",
                "url": "https://reddit.com/r/test/abc",
                "score": 150,
                "num_comments": 42,
                "top_comments": [
                    {"author": "user1", "body": "Same here, spent 3 hours on this", "score": 50},
                    {"author": "user2", "body": "Try tool Y but it's not great either", "score": 30},
                ],
                "filter_keywords": ["frustrated", "terrible"],
            }
        ]
    return OpportunityCluster(
        title=title,
        summary="Users are frustrated with existing tools",
        post_indices=[0],
        posts=posts,
    )


def _make_valid_response(**overrides):
    """Create a valid Stage 3 response dict."""
    base = {
        "title": "Tool X Alternative",
        "one_liner": "A better version of Tool X for indie developers",
        "signal_hook": "Users are frustrated with existing developer tools in this space",
        "tldr": {
            "pain": "Developers report spending hours on tasks that should take minutes",
            "competition": "Existing tools are too complex and expensive",
            "feasibility": "MVP can be built in 1-2 weeks with standard tech stack",
            "monetization": "Freemium model at $10-30/mo based on competitor pricing"
        },
        "category": "devtools",
        "pain_description": "Users report spending hours on tasks that should take minutes...",
        "user_voices": [
            {"quote": "I spent 3 hours configuring this", "source_url": "https://reddit.com/r/test/abc", "context": "Developer trying to set up CI"}
        ],
        "pain_frequency": "daily",
        "pain_severity": "painful",
        "demand_evidence": {"post_count": 5, "total_upvotes": 500, "total_comments": 120, "growth_trend": "growing"},
        "target_user": "Full-stack indie developers building SaaS products",
        "market_size_hint": "Estimated 50k potential users based on subreddit size",
        "willingness_to_pay": "Multiple users mentioned willingness to pay $20/mo",
        "competitors": [
            {"name": "Tool Y", "url": "https://tooly.com", "what_they_do": "Similar but limited", "pricing": "$30/mo", "user_complaints": "Too complex", "gap": "Simplicity"}
        ],
        "competitive_landscape": "has_gaps",
        "moat_possibility": "Deep integration with popular frameworks could create switching costs",
        "technical_complexity": "medium - requires API integrations and a decent UI",
        "suggested_approach": "Python FastAPI backend, React frontend, start with core workflow",
        "mvp_scope": "Core feature + one integration",
        "estimated_effort": "one_two_weeks",
        "key_risks": "Risk of larger company building this feature natively",
        "monetization_model": "freemium",
        "pricing_reference": "Similar tools charge $10-30/mo",
        "revenue_potential": "$2k-5k MRR within 6 months if executed well",
        "pain_score": 7.5,
        "market_score": 6.0,
        "feasibility_score": 8.0,
        "competition_score": 7.0,
        "preference_match_score": 5.0,
        "overall_score": 67.0,
        "verdict": "worth_considering - Strong pain point with manageable competition",
    }
    base.update(overrides)
    return base


@pytest.mark.anyio
async def test_analyze_cluster_returns_all_fields():
    mock_llm = AsyncMock()
    response_data = _make_valid_response()
    mock_llm.analyze.return_value = json.dumps(response_data)

    analyzer = DeepAnalyzer(llm=mock_llm)
    cluster = _make_cluster()
    result = await analyzer.analyze_cluster(cluster)

    # Check all key field groups are present
    assert result["title"] == "Tool X Alternative"
    assert result["one_liner"]
    assert result["category"] == "devtools"

    # Pain depth
    assert result["pain_description"]
    assert len(result["user_voices"]) > 0
    assert result["pain_frequency"] == "daily"
    assert result["pain_severity"] == "painful"

    # Market
    assert result["demand_evidence"]["post_count"] == 5
    assert result["target_user"]
    assert result["willingness_to_pay"]

    # Competitors
    assert len(result["competitors"]) > 0
    assert result["competitive_landscape"] == "has_gaps"

    # Feasibility
    assert result["technical_complexity"]
    assert result["mvp_scope"]
    assert result["estimated_effort"]

    # Monetization
    assert result["monetization_model"]

    # Scores
    assert 0 <= result["pain_score"] <= 10
    assert 0 <= result["market_score"] <= 10
    assert 0 <= result["overall_score"] <= 100
    assert result["verdict"]

    # Source tracking
    assert result["source_posts"] == ["t3_abc"]


@pytest.mark.anyio
async def test_analyze_cluster_uses_standard_tier():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps(_make_valid_response())

    analyzer = DeepAnalyzer(llm=mock_llm)
    await analyzer.analyze_cluster(_make_cluster())

    call_kwargs = mock_llm.analyze.call_args[1]
    assert call_kwargs["model"] == "standard"
    assert call_kwargs["system_prompt"] == STAGE3_SYSTEM_PROMPT + _PAIN_STYLE_GUIDE["en"]


@pytest.mark.anyio
async def test_analyze_cluster_includes_preference_profile():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps(_make_valid_response())

    analyzer = DeepAnalyzer(llm=mock_llm)
    await analyzer.analyze_cluster(_make_cluster(), preference_profile="I prefer devtools and CLI apps")

    prompt = mock_llm.analyze.call_args[1]["prompt"]
    assert "I prefer devtools and CLI apps" in prompt


@pytest.mark.anyio
async def test_analyze_cluster_default_preference_neutral():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps(_make_valid_response())

    analyzer = DeepAnalyzer(llm=mock_llm)
    await analyzer.analyze_cluster(_make_cluster())

    prompt = mock_llm.analyze.call_args[1]["prompt"]
    assert "No preference profile available" in prompt


@pytest.mark.anyio
async def test_analyze_cluster_recalculates_overall_score():
    """Overall score should be recalculated using the weighting formula."""
    mock_llm = AsyncMock()
    response = _make_valid_response(
        pain_score=10.0, market_score=10.0, feasibility_score=10.0,
        competition_score=10.0, preference_match_score=10.0, overall_score=50.0  # LLM gave wrong score
    )
    mock_llm.analyze.return_value = json.dumps(response)

    analyzer = DeepAnalyzer(llm=mock_llm)
    result = await analyzer.analyze_cluster(_make_cluster())

    # Should be: 10*3 + 10*2 + 10*1.5 + 10*1.5 + 10*2 = 30+20+15+15+20 = 100
    assert result["overall_score"] == 100.0


@pytest.mark.anyio
async def test_analyze_cluster_handles_invalid_json():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = "this is not json"

    analyzer = DeepAnalyzer(llm=mock_llm)
    cluster = _make_cluster()
    result = await analyzer.analyze_cluster(cluster)

    assert result["title"] == cluster.title
    assert result["overall_score"] == 0.0
    assert "failed" in result["verdict"].lower()


@pytest.mark.anyio
async def test_analyze_cluster_includes_comments_in_prompt():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps(_make_valid_response())

    analyzer = DeepAnalyzer(llm=mock_llm)
    await analyzer.analyze_cluster(_make_cluster())

    prompt = mock_llm.analyze.call_args[1]["prompt"]
    assert "Same here, spent 3 hours on this" in prompt
    assert "50 upvotes" in prompt


@pytest.mark.anyio
async def test_analyze_all_concurrent():
    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = [
        json.dumps(_make_valid_response(title="Opp 1")),
        json.dumps(_make_valid_response(title="Opp 2")),
    ]

    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_make_cluster("Cluster 1"), _make_cluster("Cluster 2")]
    results = await analyzer.analyze_all(clusters)

    assert len(results) == 2
    assert mock_llm.analyze.call_count == 2


@pytest.mark.anyio
async def test_analyze_all_empty():
    mock_llm = AsyncMock()
    analyzer = DeepAnalyzer(llm=mock_llm)

    results = await analyzer.analyze_all([])
    assert results == []
    mock_llm.analyze.assert_not_called()


# ── Tests for fast-scoring + top-N deep analysis ──────────────────────


@pytest.mark.anyio
async def test_analyze_all_fast_scores_then_deep_analyzes():
    """With 3 clusters and max_deep_analyze=2, expect 3 fast-score calls
    followed by 2 deep-analysis calls (top-2 by quick_score).
    The lowest-scored cluster should become a skeleton."""
    mock_llm = AsyncMock()

    # Fast-score responses for 3 clusters (scores: 85, 40, 72)
    fast_responses = [
        json.dumps({"quick_score": 85, "reason": "Strong pain signal"}),
        json.dumps({"quick_score": 40, "reason": "Weak signal"}),
        json.dumps({"quick_score": 72, "reason": "Moderate signal"}),
    ]
    # Deep analysis responses for the top 2 (scores 85 and 72)
    deep_responses = [
        json.dumps(_make_valid_response(title="Opp High")),
        json.dumps(_make_valid_response(title="Opp Mid")),
    ]
    mock_llm.analyze.side_effect = fast_responses + deep_responses

    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [
        _make_cluster("Cluster A"),
        _make_cluster("Cluster B"),
        _make_cluster("Cluster C"),
    ]
    results = await analyzer.analyze_all(clusters, max_deep_analyze=2)

    # 3 fast-score + 2 deep = 5 total LLM calls
    assert mock_llm.analyze.call_count == 5

    # Should return 3 results total (2 deep + 1 skeleton)
    assert len(results) == 3

    deep_results = [r for r in results if "category" in r]
    skeleton_results = [r for r in results if "category" not in r]

    assert len(deep_results) == 2
    assert len(skeleton_results) == 1

    # Skeleton should NOT carry quick_score (not a model field)
    assert "quick_score" not in skeleton_results[0]


@pytest.mark.anyio
async def test_fast_score_uses_fast_model():
    """The fast-scoring phase should use model='fast',
    while the deep analysis phase should use model='standard'."""
    mock_llm = AsyncMock()

    fast_response = json.dumps({"quick_score": 80, "reason": "Good signal"})
    deep_response = json.dumps(_make_valid_response(title="Opp 1"))
    mock_llm.analyze.side_effect = [fast_response, deep_response]

    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_make_cluster("Cluster 1")]
    await analyzer.analyze_all(clusters, max_deep_analyze=25)

    # First call = fast scoring, second call = deep analysis
    assert mock_llm.analyze.call_count == 2
    fast_call_kwargs = mock_llm.analyze.call_args_list[0][1]
    deep_call_kwargs = mock_llm.analyze.call_args_list[1][1]

    assert fast_call_kwargs["model"] == "fast"
    assert deep_call_kwargs["model"] == "standard"


@pytest.mark.anyio
async def test_analyze_all_small_count_analyzes_all():
    """When cluster count <= max_deep_analyze, all clusters get deep analysis
    (no skeletons)."""
    mock_llm = AsyncMock()

    fast_responses = [
        json.dumps({"quick_score": 90, "reason": "Great"}),
        json.dumps({"quick_score": 60, "reason": "OK"}),
    ]
    deep_responses = [
        json.dumps(_make_valid_response(title="Opp A")),
        json.dumps(_make_valid_response(title="Opp B")),
    ]
    mock_llm.analyze.side_effect = fast_responses + deep_responses

    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_make_cluster("Cluster X"), _make_cluster("Cluster Y")]
    results = await analyzer.analyze_all(clusters, max_deep_analyze=25)

    # 2 fast + 2 deep = 4 total calls
    assert mock_llm.analyze.call_count == 4

    # All results should be fully analyzed (have category field)
    assert all("category" in r for r in results)
    assert len(results) == 2


@pytest.mark.anyio
async def test_analyze_all_progress_callback_two_phases():
    """Progress callback should be invoked during the deep analysis phase."""
    mock_llm = AsyncMock()

    fast_response = json.dumps({"quick_score": 75, "reason": "Decent"})
    deep_response = json.dumps(_make_valid_response(title="Opp 1"))
    mock_llm.analyze.side_effect = [fast_response, deep_response]

    progress_calls = []

    async def track_progress(completed, total):
        progress_calls.append((completed, total))

    analyzer = DeepAnalyzer(llm=mock_llm)
    clusters = [_make_cluster("Cluster 1")]
    await analyzer.analyze_all(
        clusters, max_deep_analyze=25, on_progress=track_progress
    )

    # At least one progress call should come from the deep analysis phase
    assert len(progress_calls) >= 1


@pytest.mark.anyio
async def test_analyze_cluster_with_personalization_directive():
    """When personalization_directive is provided, it should appear in the prompt
    and override the preference_match_score."""
    mock_llm = AsyncMock()
    response = _make_valid_response()
    mock_llm.analyze.return_value = json.dumps(response)

    analyzer = DeepAnalyzer(llm=mock_llm)
    cluster = _make_cluster()
    directive = {
        "relevance_type": "core_match",
        "match_score": 7.5,
        "connection": "Directly matches Python skills",
        "analysis_angle": "From backend architecture perspective",
    }
    result = await analyzer.analyze_cluster(
        cluster,
        preference_profile="## Skills\n[a1b2c3d4] Knows Python",
        personalization_directive=directive,
    )

    # Verify directive appears in prompt
    prompt = mock_llm.analyze.call_args[1]["prompt"]
    assert "From backend architecture perspective" in prompt
    assert "core_match" in prompt

    # Verify preference_match_score overridden to directive value
    assert result["preference_match_score"] == 7.5


@pytest.mark.anyio
async def test_analyze_cluster_includes_briefing_fields():
    """Stage 3 should produce signal_hook and tldr fields."""
    mock_llm = AsyncMock()
    response = _make_valid_response(
        signal_hook="5 indie devs on Reddit complaining about the same CI/CD problem",
        tldr={
            "pain": "Developers waste hours configuring CI pipelines manually",
            "competition": "Existing tools (Jenkins, GitHub Actions) are over-engineered for solo devs",
            "feasibility": "A focused CLI tool could ship in 1-2 weeks",
            "monetization": "Freemium at $10-20/mo, similar to Railway pricing"
        },
    )
    mock_llm.analyze.return_value = json.dumps(response)

    analyzer = DeepAnalyzer(llm=mock_llm)
    cluster = _make_cluster()
    result = await analyzer.analyze_cluster(cluster, preference_profile="Likes devtools")

    assert "signal_hook" in result
    assert isinstance(result["signal_hook"], str)
    assert len(result["signal_hook"]) > 0
    assert "tldr" in result
    assert isinstance(result["tldr"], dict)
    assert set(result["tldr"].keys()) == {"pain", "competition", "feasibility", "monetization"}
