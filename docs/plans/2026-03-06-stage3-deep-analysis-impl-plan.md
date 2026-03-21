# Stage 3 Deep Analysis Optimization — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the monolithic single-LLM-call Stage 3 with a 3-step pipeline: Evidence Extraction → Market Research (with Qwen web_search) → Deep Synthesis with 7-dimension scoring.

**Architecture:** Three new analyzer modules (stage3_evidence, stage3_research, stage3_synthesis) plus a scoring anchor module. Pipeline.run_for_user() orchestrates the three steps sequentially per cluster, with clusters running concurrently. The old DeepAnalyzer is kept as fallback.

**Tech Stack:** FastAPI, SQLAlchemy async, Qwen LLM (DashScope OpenAI-compatible API + web_search), Langfuse tracing, React/TypeScript frontend.

**Design doc:** `docs/plans/2026-03-06-stage3-deep-analysis-optimization-design.md`

---

## Phase 1: Foundation

### Task 1: DB Migration — Add New Fields to Opportunity Model

**Files:**
- Modify: `backend/src/app/models/opportunity.py`
- Create: `backend/alembic/versions/<auto>_stage3_v2_fields.py` (via autogenerate)

**Step 1: Add new columns to Opportunity model**

Add after `competition_score` (line ~59) in `backend/src/app/models/opportunity.py`:

```python
    timing_score: Mapped[float] = mapped_column(Float, default=0.0)
    monetization_score: Mapped[float] = mapped_column(Float, default=0.0)
    scoring_reasoning: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    action_plan: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    barriers: Mapped[str | None] = mapped_column(Text, nullable=True)
    differentiation_angle: Mapped[str | None] = mapped_column(Text, nullable=True)
    market_assessment: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
```

**Step 2: Generate migration**

```bash
cd backend && alembic revision --autogenerate -m "stage3 v2: add timing_score, monetization_score, scoring_reasoning, action_plan, barriers, differentiation_angle, market_assessment, confidence_level"
```

**Step 3: Apply migration**

```bash
cd backend && alembic upgrade head
```

**Step 4: Verify**

```bash
cd backend && python -c "from app.models.opportunity import Opportunity; print([c.key for c in Opportunity.__table__.columns if 'timing' in c.key or 'monetization_s' in c.key or 'action_plan' in c.key])"
```

Expected: `['timing_score', 'monetization_score', 'action_plan']`

**Step 5: Commit**

```bash
git add backend/src/app/models/opportunity.py backend/alembic/versions/
git commit -m "feat(db): add stage3 v2 fields — timing_score, monetization_score, scoring_reasoning, action_plan, barriers, differentiation_angle, market_assessment, confidence_level"
```

---

### Task 2: Scoring Anchors Module

**Files:**
- Create: `backend/src/app/analyzers/stage3_scoring.py`
- Create: `backend/tests/analyzers/test_stage3_scoring.py`

**Step 1: Write tests for scoring anchor computation**

```python
# backend/tests/analyzers/test_stage3_scoring.py
import pytest
from app.analyzers.stage3_scoring import ScoringAnchors


class TestPainAnchor:
    def test_high_pain_blocking_with_engagement(self):
        pain_points = [{"severity": "blocking"}, {"severity": "blocking"}]
        data_signals = {"total_upvotes": 50, "total_comments": 20}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 7 and high == 9

    def test_medium_pain(self):
        pain_points = [{"severity": "painful"}, {"severity": "painful"}]
        data_signals = {"total_upvotes": 30, "total_comments": 10}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 5 and high == 7

    def test_low_pain(self):
        pain_points = [{"severity": "annoying"}]
        data_signals = {"total_upvotes": 5, "total_comments": 2}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 1 and high == 4


class TestMarketAnchor:
    def test_high_market(self):
        data_signals = {"platform_count": 4, "post_count": 20}
        low, high = ScoringAnchors.market_anchor(data_signals)
        assert low == 7 and high == 9

    def test_low_market(self):
        data_signals = {"platform_count": 1, "post_count": 2}
        low, high = ScoringAnchors.market_anchor(data_signals)
        assert low == 1 and high == 4


class TestCompetitionAnchor:
    def test_blue_ocean(self):
        competitors = []
        low, high = ScoringAnchors.competition_anchor(competitors)
        assert low == 8 and high == 10

    def test_red_ocean(self):
        competitors = [{"pricing": "Free"}, {"pricing": "$10/mo"}, {"pricing": "$5/mo"},
                       {"pricing": "Open Source"}, {"pricing": "$20/mo"}]
        low, high = ScoringAnchors.competition_anchor(competitors)
        assert low == 1 and high == 4


class TestTimingAnchor:
    def test_hot_timing(self):
        data_signals = {"avg_post_age_days": 3.0}
        timing_signals = {"recent_developments": "New launch in space"}
        low, high = ScoringAnchors.timing_anchor(data_signals, "rising", timing_signals)
        assert low == 7 and high == 9

    def test_declining(self):
        data_signals = {"avg_post_age_days": 30.0}
        timing_signals = {"recent_developments": "None found"}
        low, high = ScoringAnchors.timing_anchor(data_signals, "declining", timing_signals)
        assert low == 1 and high == 3


class TestMonetizationAnchor:
    def test_strong_signals(self):
        pay_signals = ["would pay $20/mo", "shut up and take my money"]
        monetization_evidence = {"paying_user_signals": "Users pay $15/mo for X"}
        pricing_landscape = "Typical SaaS pricing $10-30/mo"
        low, high = ScoringAnchors.monetization_anchor(pay_signals, pricing_landscape, monetization_evidence)
        assert low == 7 and high == 9


class TestValidateScores:
    def test_clamp_outlier(self):
        scores = {"pain_score": 9.5, "market_score": 3.0}
        anchors = {"pain": (5, 7), "market": (3, 5)}
        result = ScoringAnchors.validate_scores(scores, anchors)
        assert result["pain_score"] == 8.5  # clamped to 7 + 1.5

    def test_within_range_unchanged(self):
        scores = {"pain_score": 6.0}
        anchors = {"pain": (5, 7)}
        result = ScoringAnchors.validate_scores(scores, anchors)
        assert result["pain_score"] == 6.0


class TestComputeConfidence:
    def test_high_confidence(self):
        anchors = {"pain": (7, 9), "market": (6, 8), "competition": (5, 7)}
        assert ScoringAnchors.compute_confidence(anchors) == "high"

    def test_low_confidence(self):
        anchors = {"pain": (1, 5), "market": (1, 5), "competition": (1, 5)}
        assert ScoringAnchors.compute_confidence(anchors) == "low"


class TestOverallScore:
    def test_formula(self):
        scores = {
            "pain_score": 8.0, "market_score": 6.0, "competition_score": 5.0,
            "feasibility_score": 7.0, "timing_score": 6.0,
            "monetization_score": 5.0, "preference_match_score": 7.0,
        }
        result = ScoringAnchors.compute_overall(scores)
        expected = round(8*2.5 + 6*1.5 + 5*1.0 + 7*1.5 + 6*1.0 + 5*1.0 + 7*1.5, 1)
        assert result == expected
```

**Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3_scoring.py -v
```

Expected: FAIL (module not found)

**Step 3: Implement ScoringAnchors**

Create `backend/src/app/analyzers/stage3_scoring.py` with all static methods implementing the anchor logic, validate_scores, compute_confidence, and compute_overall as specified in the design doc (scoring section).

**Step 4: Run tests to verify they pass**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3_scoring.py -v
```

Expected: ALL PASS

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage3_scoring.py backend/tests/analyzers/test_stage3_scoring.py
git commit -m "feat(stage3): add ScoringAnchors module — data anchor computation, validation, confidence"
```

---

### Task 3: Web Search LLM Integration

**Files:**
- Modify: `backend/src/app/llm/base.py`
- Modify: `backend/src/app/llm/openai_provider.py`
- Create: `backend/tests/llm/test_web_search.py`

This task requires verifying how Qwen's DashScope API supports web_search in the OpenAI-compatible endpoint. The implementation will depend on the actual API format.

**Step 1: Research Qwen web_search API format**

Check DashScope documentation for how to enable web_search in OpenAI-compatible mode. Three possible approaches:
- `extra_body={"enable_search": True}` in chat completions
- `tools=[{"type": "web_search"}]` in chat completions
- Separate Responses API endpoint

Write a manual test script:

```python
# backend/scripts/test_qwen_web_search.py
import asyncio
from app.llm.openai_provider import OpenAICompatibleProvider
from app.config import settings

async def main():
    provider = OpenAICompatibleProvider(
        api_key=settings.qwen_api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model_map={"standard": "qwen-plus"},
    )
    # Attempt 1: extra_body
    try:
        result = await provider.analyze(
            prompt="What is the current pricing of Linear.app?",
            model="standard",
            enable_search=True,
        )
        print("enable_search=True worked:", result[:200])
    except Exception as e:
        print("enable_search failed:", e)

asyncio.run(main())
```

**Step 2: Run the test script**

```bash
cd backend && python scripts/test_qwen_web_search.py
```

Observe which approach works and adapt the provider accordingly.

**Step 3: Implement web search support**

Based on findings, ensure `OpenAICompatibleProvider.analyze()` can pass through web search parameters. The `**extra` kwargs already forward to the API, so this may work out of the box.

If a separate API endpoint is needed, add a new method `analyze_with_search()` to `LLMProvider` base class and implement in `OpenAICompatibleProvider`.

**Step 4: Write integration test**

```python
# backend/tests/llm/test_web_search.py
import pytest
from unittest.mock import AsyncMock, patch

@pytest.mark.asyncio
async def test_web_search_kwarg_forwarded():
    """Verify enable_search kwarg is passed through to the API call."""
    from app.llm.openai_provider import OpenAICompatibleProvider
    provider = OpenAICompatibleProvider(
        api_key="test", base_url="https://test.com", model_map={"standard": "test-model"},
    )
    mock_response = AsyncMock()
    mock_response.choices = [AsyncMock(message=AsyncMock(content='{"test": true}'))]
    mock_response.usage = None

    with patch.object(provider._client.chat.completions, "create", return_value=mock_response) as mock_create:
        await provider.analyze("test prompt", model="standard", enable_search=True)
        _, kwargs = mock_create.call_args
        assert kwargs.get("enable_search") is True or kwargs.get("extra_body", {}).get("enable_search") is True
```

**Step 5: Run test**

```bash
cd backend && python -m pytest tests/llm/test_web_search.py -v
```

**Step 6: Commit**

```bash
git add backend/src/app/llm/ backend/tests/llm/ backend/scripts/test_qwen_web_search.py
git commit -m "feat(llm): add web_search support for Qwen DashScope API"
```

---

## Phase 2: Three Analysis Steps

### Task 4: Step 1 — Evidence Extractor

**Files:**
- Create: `backend/src/app/analyzers/stage3_evidence.py`
- Create: `backend/tests/analyzers/test_stage3_evidence.py`

**Step 1: Write tests**

```python
# backend/tests/analyzers/test_stage3_evidence.py
import pytest
from unittest.mock import AsyncMock
from app.analyzers.stage3_evidence import EvidenceExtractor
from app.analyzers.stage2_cluster import OpportunityCluster

MOCK_EVIDENCE = {
    "pain_points": [{"description": "Slow deploys", "severity": "painful", "affected_users": "devops", "source_posts": [0]}],
    "user_quotes": [{"quote": "I spend 30 min waiting", "post_index": 0, "speaker_context": "devops engineer"}],
    "mentioned_tools": [{"name": "Jenkins", "sentiment": "negative", "mentioned_in": [0], "what_users_say": "Too slow"}],
    "workarounds": ["Manual scripts"],
    "pay_signals": [],
    "target_user_hints": ["DevOps engineers"],
    "solution_requests": ["Faster CI tool"],
    "urls_shared": [],
    "scale_indicators": [],
    "use_cases": ["CI/CD pipeline for microservices"],
}

def _make_cluster(title="Test", posts=None):
    return OpportunityCluster(
        title=title,
        summary="Test summary",
        posts=posts or [{"title": "Slow CI", "content": "I spend 30 min waiting", "source": "reddit", "source_id": "r1", "score": 50, "num_comments": 10}],
    )

@pytest.mark.asyncio
async def test_extract_single_cluster():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_EVIDENCE)
    extractor = EvidenceExtractor(llm=llm)
    result = await extractor.extract(_make_cluster())
    assert len(result["pain_points"]) == 1
    assert result["pain_points"][0]["severity"] == "painful"
    assert len(result["user_quotes"]) == 1

@pytest.mark.asyncio
async def test_extract_all_concurrent():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_EVIDENCE)
    extractor = EvidenceExtractor(llm=llm)
    clusters = [_make_cluster(f"Cluster {i}") for i in range(3)]
    results = await extractor.extract_all(clusters)
    assert len(results) == 3
    assert llm.analyze.call_count == 3

@pytest.mark.asyncio
async def test_extract_fallback_on_error():
    llm = AsyncMock()
    llm.analyze.side_effect = Exception("LLM error")
    extractor = EvidenceExtractor(llm=llm)
    result = await extractor.extract(_make_cluster())
    assert result["pain_points"] == []  # empty fallback
    assert result["user_quotes"] == []
```

**Step 2: Run tests (expect fail)**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3_evidence.py -v
```

**Step 3: Implement EvidenceExtractor**

Create `backend/src/app/analyzers/stage3_evidence.py`:
- Class `EvidenceExtractor` with `__init__(self, llm: LLMProvider)`
- Method `extract(cluster) -> dict` — formats posts with increased limits (1500 chars content, 500 chars comments, 8 comments), calls LLM with constrained extraction prompt, parses JSON
- Method `extract_all(clusters, concurrency=10, on_progress=None) -> list[dict]` — concurrent extraction with semaphore
- Method `_format_posts(cluster) -> str` — updated formatter with new limits
- Fallback: on any error, return empty evidence dict with all fields as `[]`
- Decorator: `@observe(name="stage3-step1-evidence")`

**Step 4: Run tests (expect pass)**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3_evidence.py -v
```

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage3_evidence.py backend/tests/analyzers/test_stage3_evidence.py
git commit -m "feat(stage3): add EvidenceExtractor — Step 1 constrained evidence extraction"
```

---

### Task 5: Step 2 — Market Researcher

**Files:**
- Create: `backend/src/app/analyzers/stage3_research.py`
- Create: `backend/tests/analyzers/test_stage3_research.py`

**Step 1: Write tests**

```python
# backend/tests/analyzers/test_stage3_research.py
import pytest
import json
from unittest.mock import AsyncMock
from app.analyzers.stage3_research import MarketResearcher

MOCK_RESEARCH = {
    "competitors": [{"name": "Jenkins", "url": "https://jenkins.io", "description": "CI server",
                     "pricing": "Open Source", "strengths": "Extensible", "weaknesses": "Complex setup",
                     "source": "mentioned_in_posts", "confidence": "high"}],
    "open_source_options": [{"name": "Dagger", "url": "https://dagger.io", "description": "CI toolkit"}],
    "pricing_landscape": "CI tools range from free (Jenkins) to $50-200/mo (CircleCI, GitHub Actions paid)",
    "market_context": "CI/CD market is mature but shifting toward container-native solutions",
    "timing_signals": {"recent_developments": "Dagger raised $30M in 2025", "technology_enablers": "Container-native CI",
                       "market_readiness": "growing"},
    "monetization_evidence": {"paying_user_signals": "Teams pay $50-200/mo for CI", "common_business_models": "freemium SaaS",
                              "price_sensitivity": "medium"},
    "research_notes": ""
}

MOCK_EVIDENCE = {
    "mentioned_tools": [{"name": "Jenkins", "sentiment": "negative", "mentioned_in": [0], "what_users_say": "Too slow"}],
    "urls_shared": [],
}

@pytest.mark.asyncio
async def test_research_basic_tier():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_RESEARCH)
    researcher = MarketResearcher(llm=llm)
    result = await researcher.research("CI/CD Optimization", "Faster CI tools needed", MOCK_EVIDENCE, is_deep=False)
    assert len(result["competitors"]) >= 1
    assert "enable_search" in str(llm.analyze.call_args) or llm.analyze.called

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
    assert len(deep_prompt) > len(basic_prompt)  # deep has more tasks

@pytest.mark.asyncio
async def test_research_fallback_on_error():
    llm = AsyncMock()
    llm.analyze.side_effect = Exception("Web search failed")
    researcher = MarketResearcher(llm=llm)
    result = await researcher.research("Test", "summary", MOCK_EVIDENCE, is_deep=False)
    assert result["competitors"] == []
    assert "unverified" in str(result) or result["market_context"] == ""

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
```

**Step 2: Run tests (expect fail)**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3_research.py -v
```

**Step 3: Implement MarketResearcher**

Create `backend/src/app/analyzers/stage3_research.py`:
- Class `MarketResearcher` with `__init__(self, llm: LLMProvider)`
- Method `research(title, summary, evidence, is_deep) -> dict` — builds prompt from evidence.mentioned_tools, calls LLM with `enable_search=True` (or equivalent), parses JSON
- Method `research_all(clusters_info, concurrency=5, on_progress=None) -> list[dict]` — concurrent research with semaphore
- Two prompt templates: `BASIC_RESEARCH_PROMPT` (4 tasks, cap 8) and `DEEP_RESEARCH_PROMPT` (8 tasks, cap 15)
- Fallback: on error, return empty research dict with `competitors: []`, all strings empty
- Decorator: `@observe(name="stage3-step2-research")`

**Step 4: Run tests (expect pass)**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3_research.py -v
```

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage3_research.py backend/tests/analyzers/test_stage3_research.py
git commit -m "feat(stage3): add MarketResearcher — Step 2 web-search-enabled market research"
```

---

### Task 6: Step 3 — Deep Synthesizer

**Files:**
- Create: `backend/src/app/analyzers/stage3_synthesis.py`
- Create: `backend/tests/analyzers/test_stage3_synthesis.py`

**Step 1: Write tests**

```python
# backend/tests/analyzers/test_stage3_synthesis.py
import pytest
import json
from unittest.mock import AsyncMock
from app.analyzers.stage3_synthesis import DeepSynthesizer
from app.analyzers.stage3_scoring import ScoringAnchors
from app.analyzers.stage2_cluster import OpportunityCluster

MOCK_SYNTHESIS = {
    "title": "Fast CI for Microservices",
    "one_liner": "Container-native CI that deploys in seconds, not minutes",
    "signal_hook": "8 posts across 3 platforms mention slow CI as blocking issue",
    "category": "devtools",
    "tldr": {"pain": "CI takes 30+ min", "competition": "Jenkins dominant but hated",
             "feasibility": "Buildable on Dagger", "timing": "Container CI wave", "action": "Build Dagger plugin"},
    "pain_description": "Engineers spend 30+ minutes waiting for CI...",
    "pain_frequency": "daily", "pain_severity": "painful",
    "target_user": "DevOps engineers at startups with microservice architectures",
    "market_assessment": "Growing market, shift from legacy to container-native",
    "willingness_to_pay": "Teams already pay $50-200/mo for CI",
    "competitive_landscape": "has_gaps",
    "differentiation_angle": "Focus on microservice-specific optimizations",
    "technical_complexity": "medium — leverage Dagger SDK",
    "suggested_approach": "Dagger plugin + SaaS dashboard",
    "mvp_scope": "Dagger module for parallel microservice builds",
    "estimated_effort": "one_two_weeks",
    "risks": "Dagger adoption still early; may need fallback to Docker",
    "barriers": "Users must migrate CI config; learning curve for Dagger",
    "action_plan": {
        "bird_in_hand": "Your DevOps experience and Go skills apply directly",
        "affordable_loss": "2 weekends of work, no money",
        "validation_experiment": "Build minimal Dagger module, share on r/devops",
        "first_move": "Try Dagger SDK with one of your own repos today"
    },
    "monetization_model": "freemium",
    "scoring_reasoning": {
        "pain": "Daily blocking pain, 50+ upvotes. Score 7.",
        "market": "3 platforms, 8 posts. Score 6.",
        "competition": "4 competitors but clear gap in microservices. Score 5.",
        "feasibility": "Dagger SDK available, medium complexity. Score 7.",
        "timing": "Container-native wave, Dagger funding. Score 7.",
        "monetization": "Teams pay $50-200/mo, clear pricing model. Score 6."
    },
    "pain_score": 7.0, "market_score": 6.0, "competition_score": 5.0,
    "feasibility_score": 7.0, "timing_score": 7.0, "monetization_score": 6.0,
    "verdict": "worth_considering — Strong pain signal with clear technical path via Dagger"
}

def _make_cluster():
    return OpportunityCluster(
        title="CI/CD Optimization", summary="Faster CI tools needed",
        posts=[{"title": "Slow CI", "content": "30 min waits", "source": "reddit",
                "source_id": "r1", "score": 50, "num_comments": 10}],
    )

@pytest.mark.asyncio
async def test_synthesize_single():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_SYNTHESIS)
    synthesizer = DeepSynthesizer(llm=llm)
    result = await synthesizer.synthesize(
        cluster=_make_cluster(),
        evidence={"pain_points": [{"severity": "painful"}], "user_quotes": [], "pay_signals": [],
                  "mentioned_tools": [], "workarounds": [], "solution_requests": [],
                  "target_user_hints": [], "urls_shared": [], "scale_indicators": [], "use_cases": []},
        research={"competitors": [], "pricing_landscape": "", "timing_signals": {"recent_developments": "None found"},
                  "monetization_evidence": {}, "open_source_options": [], "market_context": "", "research_notes": ""},
        data_signals={"total_upvotes": 50, "total_comments": 10, "platform_count": 3, "post_count": 8,
                      "avg_post_age_days": 5.0, "pay_signal_count": 0},
        preference_profile="DevOps engineer with Go skills",
    )
    assert result["title"] == "Fast CI for Microservices"
    assert "pain_score" in result

@pytest.mark.asyncio
async def test_synthesize_injects_evidence_and_research():
    """Verify user_voices comes from evidence, competitors from research."""
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_SYNTHESIS)
    synthesizer = DeepSynthesizer(llm=llm)
    evidence = {"user_quotes": [{"quote": "Real quote", "post_index": 0, "speaker_context": "dev"}],
                "pain_points": [], "pay_signals": [], "mentioned_tools": [], "workarounds": [],
                "solution_requests": [], "target_user_hints": [], "urls_shared": [],
                "scale_indicators": [], "use_cases": []}
    research = {"competitors": [{"name": "Jenkins", "url": "https://jenkins.io"}],
                "pricing_landscape": "", "timing_signals": {"recent_developments": "None found"},
                "monetization_evidence": {}, "open_source_options": [], "market_context": "", "research_notes": ""}
    result = await synthesizer.synthesize(
        cluster=_make_cluster(), evidence=evidence, research=research,
        data_signals={"total_upvotes": 10, "total_comments": 5, "platform_count": 1, "post_count": 1,
                      "avg_post_age_days": 10.0, "pay_signal_count": 0},
        preference_profile="",
    )
    # user_voices should be injected from evidence, not from LLM
    assert result["user_voices"] == evidence["user_quotes"]
    # competitors should be injected from research, not from LLM
    assert result["competitors"] == research["competitors"]

@pytest.mark.asyncio
async def test_synthesize_validates_scores():
    """Verify scores are clamped by data anchors."""
    llm = AsyncMock()
    inflated = dict(MOCK_SYNTHESIS)
    inflated["pain_score"] = 10.0  # above anchor range
    llm.analyze.return_value = json.dumps(inflated)
    synthesizer = DeepSynthesizer(llm=llm)
    result = await synthesizer.synthesize(
        cluster=_make_cluster(),
        evidence={"pain_points": [{"severity": "annoying"}], "user_quotes": [], "pay_signals": [],
                  "mentioned_tools": [], "workarounds": [], "solution_requests": [],
                  "target_user_hints": [], "urls_shared": [], "scale_indicators": [], "use_cases": []},
        research={"competitors": [], "pricing_landscape": "", "timing_signals": {"recent_developments": "None found"},
                  "monetization_evidence": {}, "open_source_options": [], "market_context": "", "research_notes": ""},
        data_signals={"total_upvotes": 5, "total_comments": 2, "platform_count": 1, "post_count": 1,
                      "avg_post_age_days": 20.0, "pay_signal_count": 0},
        preference_profile="",
    )
    assert result["pain_score"] < 10.0  # should be clamped
```

**Step 2: Run tests (expect fail)**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3_synthesis.py -v
```

**Step 3: Implement DeepSynthesizer**

Create `backend/src/app/analyzers/stage3_synthesis.py`:
- Class `DeepSynthesizer` with `__init__(self, llm: LLMProvider)`
- Method `synthesize(cluster, evidence, research, data_signals, preference_profile, language, personalization_directive, history_context, trend_direction) -> dict`
  - Compute scoring anchors via `ScoringAnchors`
  - Build prompt with 9 modules (as specified in design)
  - Call LLM, parse JSON
  - **Inject** `user_voices` from evidence (not LLM output)
  - **Inject** `competitors` from research (not LLM output)
  - Validate scores via `ScoringAnchors.validate_scores()`
  - Compute `overall_score` via `ScoringAnchors.compute_overall()`
  - Compute `confidence_level` via `ScoringAnchors.compute_confidence()`
- Method `synthesize_all(items, concurrency=5, on_progress=None) -> list[dict]`
- Three relevance_type directive templates: `CORE_MATCH_DIRECTIVE`, `ADJACENT_DIRECTIVE`, `DISCOVERY_DIRECTIVE`
- System prompt and user prompt templates
- Decorator: `@observe(name="stage3-step3-synthesis")`

**Step 4: Run tests (expect pass)**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3_synthesis.py -v
```

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage3_synthesis.py backend/tests/analyzers/test_stage3_synthesis.py
git commit -m "feat(stage3): add DeepSynthesizer — Step 3 with 7-dim scoring and effectuation action plans"
```

---

## Phase 3: Integration

### Task 7: Pipeline Orchestration

**Files:**
- Modify: `backend/src/app/services/pipeline.py` (method `run_for_user`)
- Modify: `backend/src/app/services/pipeline_factory.py`
- Modify: `backend/tests/api/test_opportunities.py` (update mocks if needed)

**Step 1: Update pipeline_factory.py to wire new modules**

In `create_pipeline()`, add imports and instantiation:

```python
from app.analyzers.stage3_evidence import EvidenceExtractor
from app.analyzers.stage3_research import MarketResearcher
from app.analyzers.stage3_synthesis import DeepSynthesizer
```

Pass new modules to `AnalysisPipeline.__init__()`.

**Step 2: Update AnalysisPipeline.__init__ to accept new modules**

Add optional parameters:
```python
evidence_extractor: EvidenceExtractor | None = None,
market_researcher: MarketResearcher | None = None,
deep_synthesizer: DeepSynthesizer | None = None,
```

**Step 3: Rewrite the Stage 3 section of `run_for_user()`**

Replace the current `self.deep_analyzer.analyze_all()` call with the 3-step flow:

```python
# Step 1: Evidence extraction (all clusters)
evidence_results = await self.evidence_extractor.extract_all(
    shared_result.clusters, on_progress=_step1_progress,
)

# Compute research priorities and determine tiers
research_priorities = []
for i, cluster in enumerate(shared_result.clusters):
    qs = quick_scores[i]  # from quick_score phase
    ms = prematch_results[i].match_score if prematch_results else 5.0
    priority = qs * 0.5 + ms * 10 * 0.5
    research_priorities.append((i, priority))
research_priorities.sort(key=lambda x: x[1], reverse=True)
deep_indices = {idx for idx, _ in research_priorities[:5]}

# Step 2: Market research (all clusters, tiered)
research_items = [
    {"title": c.title, "summary": c.summary,
     "evidence": evidence_results[i], "is_deep": i in deep_indices}
    for i, c in enumerate(shared_result.clusters)
]
research_results = await self.market_researcher.research_all(
    research_items, on_progress=_step2_progress,
)

# Step 3: Deep synthesis (all clusters, uniform)
synthesis_items = [...]  # assemble per design
opportunity_dicts = await self.deep_synthesizer.synthesize_all(
    synthesis_items, on_progress=_step3_progress,
)
```

**Step 4: Update post-processing**

Update the loop that processes `opportunity_dicts`:
- Use new `overall_score` formula (7 dimensions)
- Inject `confidence_level` (already computed in synthesizer)
- Map `matched_fact_ids` as before
- Continue computing `data_signals`, `source_platforms`, `trend_direction` as before

**Step 5: Run existing tests**

```bash
cd backend && python -m pytest tests/ -v
```

Fix any broken tests due to new constructor parameters (add None defaults).

**Step 6: Commit**

```bash
git add backend/src/app/services/pipeline.py backend/src/app/services/pipeline_factory.py
git commit -m "feat(pipeline): wire 3-step Stage 3 — evidence extraction, market research, deep synthesis"
```

---

### Task 8: Update Frontend Types and API

**Files:**
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/components/opportunity-detail.tsx`

**Step 1: Update Opportunity interface in types.ts**

Add new fields:
```typescript
  timing_score: number;
  monetization_score: number;
  scoring_reasoning?: Record<string, string> | null;
  action_plan?: {
    bird_in_hand: string;
    affordable_loss: string;
    validation_experiment: string;
    first_move: string;
  } | null;
  barriers?: string | null;
  differentiation_angle?: string | null;
  market_assessment?: string | null;
  confidence_level?: "high" | "medium" | "low" | null;
```

Update `tldr` type:
```typescript
  tldr?: {
    pain: string;
    competition: string;
    feasibility: string;
    timing: string;   // was: monetization
    action: string;   // new
  } | null;
```

Keep old fields for backward compatibility but mark optional:
```typescript
  demand_evidence?: {...} | null;  // deprecated
  moat_possibility?: string | null;  // deprecated
  revenue_potential?: string | null;  // deprecated
  pricing_reference?: string | null;  // deprecated
  market_size_hint?: string | null;  // deprecated
```

**Step 2: Update opportunity-detail.tsx**

- Add Timing and Monetization scores to the score breakdown section
- Add `scoring_reasoning` as expandable accordion per dimension
- Add `action_plan` section with effectuation fields (highlighted)
- Add `barriers` display separate from `risks`/`key_risks`
- Add `confidence_level` badge near the score
- Replace `moat_possibility` display with `differentiation_angle`
- Replace `market_size_hint` with `market_assessment`
- Handle backward compat: show old fields if new ones are null

**Step 3: Update briefing cards**

- `HighlightCard.tsx`: update tldr grid to show 5 fields if available (pain, competition, feasibility, timing, action)
- Add confidence badge to cards

**Step 4: Build and verify**

```bash
cd frontend && npm run build
```

Expected: No TypeScript errors.

**Step 5: Commit**

```bash
git add frontend/src/
git commit -m "feat(frontend): update types and detail page for stage3 v2 — 7-dim scores, action_plan, confidence"
```

---

## Phase 4: Verification

### Task 9: End-to-End Test

**Files:**
- Create: `backend/scripts/test_stage3_v2.py`

**Step 1: Write E2E test script**

```python
# backend/scripts/test_stage3_v2.py
"""
End-to-end test for the new 3-step Stage 3 pipeline.
Runs Step 1 → Step 2 → Step 3 on a single mock cluster and prints results.
"""
import asyncio
import json
from app.analyzers.stage2_cluster import OpportunityCluster
from app.analyzers.stage3_evidence import EvidenceExtractor
from app.analyzers.stage3_research import MarketResearcher
from app.analyzers.stage3_synthesis import DeepSynthesizer
from app.llm import get_llm_provider

async def main():
    llm = get_llm_provider()

    cluster = OpportunityCluster(
        title="AI Code Review Tools",
        summary="Developers want automated code review that understands context",
        posts=[
            {"title": "Why is code review still manual?", "content": "I spend 2 hours a day reviewing PRs. Copilot can write code but can't review it properly. We need something that understands our codebase conventions and catches real bugs, not just linting issues.",
             "source": "reddit", "community": "r/programming", "source_id": "r_001",
             "score": 234, "num_comments": 89, "url": "https://reddit.com/r/programming/1",
             "top_comments": [
                 {"body": "Same here. 60% of my review comments are about style, not logic. A tool should handle that.", "score": 45},
                 {"body": "I tried CodeRabbit but it misses context. Would pay $50/seat for something better.", "score": 32},
             ]},
            {"title": "Tired of superficial AI code review", "content": "Every AI review tool just does surface-level checks. None of them understand our architecture patterns.",
             "source": "hn", "community": "hackernews", "source_id": "hn_001",
             "score": 156, "num_comments": 67, "url": "https://news.ycombinator.com/item?id=001",
             "top_comments": [
                 {"body": "Agreed. We built custom rules on top of CodeClimate but it's fragile.", "score": 12},
             ]},
        ],
    )

    print("=" * 60)
    print("Step 1: Evidence Extraction")
    print("=" * 60)
    extractor = EvidenceExtractor(llm=llm)
    evidence = await extractor.extract(cluster)
    print(json.dumps(evidence, indent=2, ensure_ascii=False)[:2000])

    print("\n" + "=" * 60)
    print("Step 2: Market Research")
    print("=" * 60)
    researcher = MarketResearcher(llm=llm)
    research = await researcher.research(
        title=cluster.title, summary=cluster.summary,
        evidence=evidence, is_deep=True,
    )
    print(json.dumps(research, indent=2, ensure_ascii=False)[:2000])

    print("\n" + "=" * 60)
    print("Step 3: Deep Synthesis")
    print("=" * 60)
    synthesizer = DeepSynthesizer(llm=llm)
    data_signals = {
        "post_count": 2, "total_upvotes": 390, "total_comments": 156,
        "platform_count": 2, "avg_post_age_days": 3.0,
        "pay_signal_count": 1, "has_willingness_to_pay": True,
        "max_single_post_score": 234,
    }
    result = await synthesizer.synthesize(
        cluster=cluster, evidence=evidence, research=research,
        data_signals=data_signals,
        preference_profile="## Interests\n[abc12345] Full-stack development (3 evidence, recent)",
        language="en",
        personalization_directive={"relevance_type": "core_match", "match_score": 7.5,
                                    "connection": "Directly relevant to dev workflow",
                                    "analysis_angle": "Focus on IDE integration angle"},
    )
    print(json.dumps(result, indent=2, ensure_ascii=False)[:3000])

    print("\n" + "=" * 60)
    print("Scores")
    print("=" * 60)
    for key in ["pain_score", "market_score", "competition_score", "feasibility_score",
                "timing_score", "monetization_score", "overall_score", "confidence_level"]:
        print(f"  {key}: {result.get(key)}")
    print(f"  verdict: {result.get('verdict', '')[:100]}")

asyncio.run(main())
```

**Step 2: Run E2E test**

```bash
cd backend && python scripts/test_stage3_v2.py
```

Verify:
- Step 1 extracts real quotes and tool names
- Step 2 returns competitors with real URLs (web search working)
- Step 3 produces scored analysis with scoring_reasoning
- Scores are within data anchor ranges
- confidence_level is computed
- action_plan has bird_in_hand referencing user profile

**Step 3: Run full test suite**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: ALL PASS

**Step 4: Commit**

```bash
git add backend/scripts/test_stage3_v2.py
git commit -m "test(stage3): add E2E test script for 3-step analysis pipeline"
```

---

### Task 10: Final — Run Full Pipeline and Verify

**Step 1: Start the backend**

```bash
cd backend && uvicorn app.main:app --reload --app-dir src
```

**Step 2: Trigger a pipeline run via the frontend or API**

Verify SSE progress events show the 3 steps:
- "Extracting evidence (X/25)"
- "Researching markets (X/25)"
- "Deep analysis (X/25)"

**Step 3: Check the generated opportunities in the frontend**

Verify:
- New fields display correctly (timing_score, monetization_score, confidence, action_plan)
- Competitors have real URLs (clickable)
- Scoring reasoning is visible
- Backward compatibility: old opportunities still display correctly

**Step 4: Final commit**

```bash
git add -A
git commit -m "feat(stage3): complete 3-step deep analysis with web search, 7-dim scoring, effectuation actions"
```

---

## Summary

| Phase | Tasks | Description |
|-------|-------|-------------|
| **Phase 1** | 1-3 | Foundation: DB migration, scoring module, web search integration |
| **Phase 2** | 4-6 | Three steps: evidence extractor, market researcher, deep synthesizer |
| **Phase 3** | 7-8 | Integration: pipeline wiring, frontend updates |
| **Phase 4** | 9-10 | Verification: E2E test, full pipeline run |

**Estimated scope**: ~10 tasks, each with TDD steps. Major code changes are in 4 new files + 2 modified files (pipeline.py, pipeline_factory.py) + frontend updates.
