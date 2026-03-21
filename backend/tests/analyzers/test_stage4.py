import pytest
import json
from unittest.mock import AsyncMock
from app.analyzers.stage4_report import ReportGenerator


def _make_opportunity(title, score, category="devtools", id="", **kwargs):
    return {
        "id": id,
        "title": title,
        "one_liner": f"One liner for {title}",
        "category": category,
        "pain_description": f"Pain for {title}",
        "pain_type": kwargs.get("pain_type", "pain_point"),
        "target_user": "Indie developers",
        "overall_score": score,
        "verdict": "worth_considering - Good opportunity",
        "confidence_level": kwargs.get("confidence_level", "medium"),
        "trend_direction": kwargs.get("trend_direction", "new"),
        "source_platforms": kwargs.get("source_platforms", {"reddit": 3}),
        "cross_platform_count": kwargs.get("cross_platform_count", 1),
        "data_signals": kwargs.get("data_signals", {
            "post_count": 3, "total_upvotes": 100,
            "total_comments": 20, "platform_count": 1,
        }),
        "relevance_type": kwargs.get("relevance_type", "discovery"),
        "preference_match_score": kwargs.get("preference_match_score", 5.0),
        "preference_match_reason": kwargs.get("preference_match_reason"),
    }


MOCK_PIPELINE_STATS = {
    "posts_collected": 2847,
    "stage1_passed": 320,
    "clusters_formed": 30,
    "source_breakdown": {"reddit": 1200, "hn": 800, "v2ex": 500, "rss": 347},
    "platform_count": 4,
}


@pytest.mark.anyio
async def test_generate_returns_briefing():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "briefing": "AI agent tooling is heating up today."
    })
    gen = ReportGenerator(llm=mock_llm)
    opps = [_make_opportunity("Test", 80, id="id-1")]

    result = await gen.generate(opps, pipeline_stats=MOCK_PIPELINE_STATS)

    assert "briefing" in result
    assert result["briefing"] == "AI agent tooling is heating up today."


@pytest.mark.anyio
async def test_generate_categorizes_by_relative_ranking():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    opps = [
        _make_opportunity("Top", 85, id="id-1"),
        _make_opportunity("Second", 72, id="id-2"),
        _make_opportunity("Third", 55, id="id-3"),
        _make_opportunity("Fourth", 30, id="id-4"),
    ]

    result = await gen.generate(opps, pipeline_stats=MOCK_PIPELINE_STATS)

    # Relative ranking: #1 = high, next ceil(3/2)=2 = notable, rest = low
    assert result["high_priority_ids"] == ["id-1"]
    assert result["notable_ids"] == ["id-2", "id-3"]
    assert result["low_priority_ids"] == ["id-4"]


@pytest.mark.anyio
async def test_generate_funnel_stats():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    opps = [_make_opportunity("Test", 80, id="id-1")]

    result = await gen.generate(opps, pipeline_stats=MOCK_PIPELINE_STATS)

    fs = result["funnel_stats"]
    assert fs["total_posts"] == 2847
    assert fs["stage1_passed"] == 320
    assert fs["platform_count"] == 4


@pytest.mark.anyio
async def test_generate_prompt_contains_tier_data():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    opps = [
        _make_opportunity("Agent Builder", 80, category="AI", id="id-1"),
        _make_opportunity("Dev Tool", 55, category="devtools", id="id-2"),
    ]

    await gen.generate(opps, pipeline_stats=MOCK_PIPELINE_STATS)

    prompt = mock_llm.analyze.call_args[1]["prompt"]
    # High priority list should contain the high-scoring opportunity
    assert "Agent Builder" in prompt
    # Notable list should contain the notable opportunity
    assert "Dev Tool" in prompt


@pytest.mark.anyio
async def test_generate_prompt_includes_user_narrative():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    await gen.generate(
        [_make_opportunity("Test", 80)],
        pipeline_stats=MOCK_PIPELINE_STATS,
        user_narrative="SaaS developer who loves CLI tools",
    )

    system_prompt = mock_llm.analyze.call_args[1]["system_prompt"]
    assert "SaaS developer who loves CLI tools" in system_prompt


@pytest.mark.anyio
async def test_generate_uses_standard_model():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    await gen.generate(
        [_make_opportunity("Test", 80)], pipeline_stats=MOCK_PIPELINE_STATS
    )

    assert mock_llm.analyze.call_args[1]["model"] == "standard"


@pytest.mark.anyio
async def test_generate_handles_empty_opportunities():
    mock_llm = AsyncMock()
    gen = ReportGenerator(llm=mock_llm)

    result = await gen.generate([], pipeline_stats=MOCK_PIPELINE_STATS)

    assert result["briefing"]
    assert result["high_priority_ids"] == []
    mock_llm.analyze.assert_not_called()


@pytest.mark.anyio
async def test_generate_handles_llm_failure():
    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = Exception("LLM error")
    gen = ReportGenerator(llm=mock_llm)

    result = await gen.generate(
        [_make_opportunity("Test", 80, category="SaaS")],
        pipeline_stats=MOCK_PIPELINE_STATS,
    )

    assert "briefing" in result
    assert "SaaS" in result["briefing"]


@pytest.mark.anyio
async def test_generate_relative_ranking_two_items():
    """With 2 items: #1 = high, #2 = notable, none in low."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    opps = [
        _make_opportunity("First", 45, id="id-1"),
        _make_opportunity("Second", 30, id="id-2"),
    ]

    result = await gen.generate(opps, pipeline_stats=MOCK_PIPELINE_STATS)

    assert result["high_priority_ids"] == ["id-1"]
    assert result["notable_ids"] == ["id-2"]
    assert result["low_priority_ids"] == []


@pytest.mark.anyio
async def test_generate_cross_platform_in_prompt():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    opp = _make_opportunity(
        "Multi Plat", 80, id="id-1",
        cross_platform_count=3,
    )
    await gen.generate([opp], pipeline_stats=MOCK_PIPELINE_STATS)

    prompt = mock_llm.analyze.call_args[1]["prompt"]
    assert "cross-platform: 3" in prompt
