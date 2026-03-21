# tests/test_integration.py
"""End-to-end integration test for the full analysis pipeline.

Mocks: Reddit API (collector), LLM API
Real: RoughFilter logic, OpportunityClusterer logic,
      DeepAnalyzer logic, ReportGenerator logic, Pipeline orchestration
"""
import pytest
import json
import uuid
import numpy as np
from unittest.mock import AsyncMock, MagicMock
from app.services.pipeline import AnalysisPipeline
from app.collectors.base import CollectedPost
from app.analyzers.stage1_filter import RoughFilter
from app.analyzers.stage2_cluster import OpportunityClusterer
from app.analyzers.stage3_deep_analysis import DeepAnalyzer
from app.analyzers.stage4_report import ReportGenerator

TEST_USER_ID = uuid.uuid4()


def _make_mock_session():
    """Create a mock async session that handles UserRepo operations."""
    session = AsyncMock()
    result_mock = MagicMock()
    result_mock.scalar_one_or_none.return_value = None
    result_mock.scalars.return_value.all.return_value = []
    session.execute.return_value = result_mock
    return session


def _make_mock_embedding(n_posts: int):
    """Create a mock embedding service that returns deterministic vectors.

    Posts 0 and 2 (CRM posts) get similar vectors, post 1 (invoice) gets a different one.
    This ensures proper HAC clustering when n_posts > 2.
    """
    mock_embedding = AsyncMock()

    async def _embed(texts):
        n = len(texts)
        # Create random-ish embeddings with controlled similarity
        rng = np.random.RandomState(42)
        base = rng.randn(n, 128).astype(np.float32)
        # Make posts 0 and 2 (CRM) similar to each other by sharing a strong signal
        if n >= 3:
            crm_signal = rng.randn(128).astype(np.float32) * 3
            base[0] += crm_signal
            base[2] += crm_signal
        return base

    mock_embedding.embed = _embed
    return mock_embedding

# ---- Realistic mock data ----

MOCK_REDDIT_POSTS = [
    CollectedPost(
        source="reddit", source_id="t3_abc123", community="SaaS",
        title="I'm so frustrated with existing CRM tools - they all suck for solo founders",
        content="I've tried HubSpot, Salesforce, and Pipedrive. They're all designed for sales teams of 10+. As a solo founder doing $3k MRR, I just need something simple that tracks my 50 leads without the enterprise bloat. Spent 3 hours yesterday trying to set up a simple pipeline in HubSpot. This is insane.",
        top_comments=[
            {"author": "indie_maker", "body": "100% agree. I ended up building a Notion template for this. Would pay $20/mo for a proper tool.", "score": 87},
            {"author": "saas_dev", "body": "Someone should build a simple CRM for indie hackers. Just leads + pipeline + email. Nothing else.", "score": 52},
            {"author": "founder_joe", "body": "I use a spreadsheet. It's not great but at least it doesn't take 3 hours to set up.", "score": 34},
        ],
        url="https://reddit.com/r/SaaS/comments/abc123",
        score=234, num_comments=67, author="frustrated_founder", posted_at=1700000000.0,
    ),
    CollectedPost(
        source="reddit", source_id="t3_def456", community="startups",
        title="Why is there no simple invoicing tool that integrates with Stripe?",
        content="I use Stripe for payments but generating proper invoices is a pain. QuickBooks is overkill, FreshBooks is expensive, and Wave shut down their invoicing. I just want: connect Stripe, auto-generate invoices, send to customers. That's it.",
        top_comments=[
            {"author": "stripe_user", "body": "I've been looking for exactly this. Would pay for it.", "score": 45},
            {"author": "dev_123", "body": "Stripe has built-in invoicing but it's very basic.", "score": 22},
        ],
        url="https://reddit.com/r/startups/comments/def456",
        score=156, num_comments=34, author="invoice_hater", posted_at=1700000100.0,
    ),
    CollectedPost(
        source="reddit", source_id="t3_ghi789", community="webdev",
        title="Check out my new React component library",
        content="I built this cool component library and wanted to share with the community.",
        top_comments=[{"author": "user1", "body": "Looks nice!", "score": 5}],
        url="https://reddit.com/r/webdev/comments/ghi789",
        score=45, num_comments=12, author="self_promoter", posted_at=1700000200.0,
    ),
    CollectedPost(
        source="reddit", source_id="t3_jkl012", community="SaaS",
        title="CRM recommendations for a one-person business?",
        content="I need a CRM but everything I find is way too complex. I have maybe 30 active leads at any time. Looking for something dead simple.",
        top_comments=[
            {"author": "simple_crm_fan", "body": "Tried them all. Nothing works well for solopreneurs.", "score": 28},
        ],
        url="https://reddit.com/r/SaaS/comments/jkl012",
        score=89, num_comments=23, author="solo_biz", posted_at=1700000300.0,
    ),
    CollectedPost(
        source="reddit", source_id="t3_hiring1", community="webdev",
        title="We are hiring senior developers",
        content="Join our team!",
        top_comments=[], url="https://reddit.com/r/webdev/comments/hiring1",
        score=5, num_comments=2, author="recruiter", posted_at=1700000400.0,
    ),
]

# Realistic LLM responses for each stage.
# Since keyword filtering is inside the collector (which we mock), all 5 posts
# reach Stage 1. Stage 1 now uses batch mode: 1 LLM call for all posts.
# We mark posts 2 (self-promo) and 4 (hiring) as no pain point.
STAGE1_BATCH_RESPONSE = json.dumps({"results": [
    {"index": 0, "has_pain_point": True, "keywords": ["CRM", "solo founders", "enterprise bloat"], "pain_type": "tooling_gap", "opportunity_score": 4},
    {"index": 1, "has_pain_point": True, "keywords": ["invoicing", "Stripe integration"], "pain_type": "workflow_friction", "opportunity_score": 3},
    {"index": 2, "has_pain_point": False, "keywords": [], "pain_type": "", "opportunity_score": 0},
    {"index": 3, "has_pain_point": True, "keywords": ["CRM", "solopreneur", "simple"], "pain_type": "tooling_gap", "opportunity_score": 3},
    {"index": 4, "has_pain_point": False, "keywords": [], "pain_type": "", "opportunity_score": 0},
]})

STAGE2_RESPONSE = json.dumps({
    "clusters": [
        {
            "title": "Simple CRM for Solo Founders",
            "summary": "Multiple solopreneurs frustrated with enterprise CRM tools. They need a dead-simple CRM for managing 30-50 leads without the complexity of HubSpot or Salesforce.",
            "post_indices": [0, 2]
        },
        {
            "title": "Stripe Invoice Automation Tool",
            "summary": "Developer wants a simple tool that connects to Stripe and auto-generates proper invoices without the overhead of full accounting software.",
            "post_indices": [1]
        }
    ]
})

STAGE3_RESPONSES = [
    # CRM opportunity
    json.dumps({
        "title": "SimpleCRM - Dead Simple CRM for Solo Founders",
        "one_liner": "A minimal CRM designed for solopreneurs managing under 100 leads",
        "category": "saas",
        "pain_description": "Solo founders and indie hackers are stuck choosing between enterprise CRMs (HubSpot, Salesforce) that take hours to configure and simple spreadsheets that lack CRM features. They need a tool that respects their time and small scale — just leads, a pipeline view, and basic email tracking. Multiple users report spending 3+ hours just setting up existing tools.",
        "user_voices": [
            {"quote": "I've tried HubSpot, Salesforce, and Pipedrive. They're all designed for sales teams of 10+.", "source_url": "https://reddit.com/r/SaaS/comments/abc123", "context": "Solo founder doing $3k MRR, frustrated with setup complexity"},
            {"quote": "Would pay $20/mo for a proper tool.", "source_url": "", "context": "Commenter agreeing with the need"},
            {"quote": "Someone should build a simple CRM for indie hackers. Just leads + pipeline + email. Nothing else.", "source_url": "", "context": "Developer suggesting the exact product scope"}
        ],
        "pain_frequency": "daily",
        "pain_severity": "painful",
        "demand_evidence": {"post_count": 2, "total_upvotes": 323, "total_comments": 90, "growth_trend": "growing"},
        "target_user": "Solo SaaS founders and indie hackers with $0-10k MRR, managing under 100 leads",
        "market_size_hint": "r/SaaS has 85k members. Conservative estimate: 5-10% are solopreneurs needing a CRM = 4k-8k potential users at $15-20/mo = $720k-1.9M TAM",
        "willingness_to_pay": "Direct evidence: user stated 'would pay $20/mo'. Multiple others express frustration strong enough to suggest willingness.",
        "competitors": [
            {"name": "HubSpot Free", "url": "https://hubspot.com", "what_they_do": "Full-featured CRM with free tier", "pricing": "Free - $50/mo", "user_complaints": "Too complex for solo use, 3+ hours to set up basic pipeline", "gap": "Simplicity for solopreneurs"},
            {"name": "Notion CRM templates", "url": "https://notion.so", "what_they_do": "DIY CRM using Notion databases", "pricing": "Free - $10/mo", "user_complaints": "Not a real CRM, lacks pipeline view and email integration", "gap": "Purpose-built CRM features"}
        ],
        "competitive_landscape": "has_gaps",
        "moat_possibility": "Opinionated simplicity is itself a moat — competitors won't simplify because their enterprise customers demand features. Community-driven templates and integrations with indie-popular tools (Stripe, Lemonsqueezy) create stickiness.",
        "technical_complexity": "medium - Standard CRUD app with pipeline UI, but email integration adds complexity",
        "suggested_approach": "Python FastAPI backend, React frontend. Start with leads + kanban pipeline. Add Stripe integration for revenue tracking.",
        "mvp_scope": "Contact list, kanban pipeline view, basic notes. No email integration in v1.",
        "estimated_effort": "one_two_weeks",
        "key_risks": "1. HubSpot could launch a 'solo mode'. 2. Market may be too small for significant revenue. 3. Users might not pay enough to sustain development.",
        "monetization_model": "freemium",
        "pricing_reference": "HubSpot Free exists but is complex. Notion templates are $0-20 one-time. Sweet spot: $15-20/mo subscription.",
        "revenue_potential": "Conservative: 200 users at $15/mo = $3k MRR in year 1. Optimistic: 500 users at $20/mo = $10k MRR.",
        "pain_score": 8.0,
        "market_score": 6.5,
        "feasibility_score": 8.0,
        "competition_score": 7.0,
        "preference_match_score": 5.0,
        "overall_score": 70.0,
        "verdict": "worth_considering - Strong pain point with direct willingness to pay. Competition exists but has clear gaps. Achievable MVP in 1-2 weeks."
    }),
    # Invoice opportunity
    json.dumps({
        "title": "StripeInvoice - Auto-Invoice Generator for Stripe",
        "one_liner": "Connect your Stripe account and automatically generate and send professional invoices",
        "category": "saas",
        "pain_description": "Developers and small businesses using Stripe for payments lack a simple way to generate proper invoices. Built-in Stripe invoicing is too basic, while QuickBooks is overkill.",
        "user_voices": [
            {"quote": "I just want: connect Stripe, auto-generate invoices, send to customers. That's it.", "source_url": "https://reddit.com/r/startups/comments/def456", "context": "Developer frustrated with invoice workflow"}
        ],
        "pain_frequency": "weekly",
        "pain_severity": "annoying",
        "demand_evidence": {"post_count": 1, "total_upvotes": 156, "total_comments": 34, "growth_trend": "stable"},
        "target_user": "Solo developers and small SaaS businesses using Stripe for payments",
        "market_size_hint": "Stripe has millions of businesses. Even 0.01% = thousands of potential users.",
        "willingness_to_pay": "One user mentioned willingness to pay, but evidence is thin from a single post.",
        "competitors": [{"name": "Stripe Invoicing", "url": "https://stripe.com/invoicing", "what_they_do": "Basic invoice generation within Stripe", "pricing": "0.4% per invoice", "user_complaints": "Very basic, limited customization", "gap": "Better templates and automation"}],
        "competitive_landscape": "has_gaps",
        "moat_possibility": "Stripe API integration depth. Could build a marketplace of invoice templates.",
        "technical_complexity": "low - Stripe API is well documented, mainly a wrapper with UI",
        "suggested_approach": "Next.js or FastAPI, Stripe API, PDF generation",
        "mvp_scope": "Connect Stripe account, list recent charges, generate invoice PDF, send via email",
        "estimated_effort": "days",
        "key_risks": "1. Stripe could improve their own invoicing. 2. Single point of evidence (one post).",
        "monetization_model": "usage_based",
        "pricing_reference": "Stripe charges 0.4% per invoice. Could charge flat $10-20/mo for unlimited.",
        "revenue_potential": "$1k-3k MRR in year 1 if marketed well.",
        "pain_score": 5.5,
        "market_score": 6.0,
        "feasibility_score": 9.0,
        "competition_score": 5.0,
        "preference_match_score": 5.0,
        "overall_score": 60.5,
        "verdict": "worth_considering - Easy to build but pain evidence is thin. Could be a good quick project to validate."
    }),
]

STAGE4_RESPONSE = json.dumps({
    "briefing": "Today's scan of 5 posts across SaaS and startups subreddits revealed 2 product opportunities from 3 pain-point posts.\n\nThe standout finding is the CRM space for solo founders (score: 70.0). Multiple users across different posts are frustrated with the same problem: enterprise CRM tools are way too complex for solopreneurs managing under 100 leads. Direct willingness to pay ($20/mo) was expressed, and the MVP scope is achievable in 1-2 weeks.\n\nA secondary opportunity in Stripe invoice automation (score: 60.5) has thinner evidence but extremely low technical complexity — this could be shipped in days as a quick validation.\n\nThe 'simplicity for solopreneurs' theme is strong today. Both opportunities stem from the same root cause: tools built for teams of 10+ being imposed on solo operators."
})


@pytest.mark.anyio
async def test_full_pipeline_integration():
    """Test the full pipeline with realistic mock data.

    Flow:
    - Collector returns 5 posts (keyword filter is inside collector, which is mocked)
    - Stage 1: All 5 posts go to RoughFilter; LLM marks 3 as pain points
    - Stage 2: 3 pain-point posts clustered into 2 groups via LLM
    - Stage 3: 2 clusters deep-analyzed into 2 opportunities
    - Stage 4: Report generated from the 2 opportunities
    - Total LLM calls: 5 + 1 + 2 + 1 = 9
    """

    # Setup mock LLM that returns stage-appropriate responses.
    # The pipeline now uses batch Stage 1, HAC + LLM naming/review for Stage 2,
    # so we use a smart mock that returns appropriate responses based on the prompt.
    mock_llm = AsyncMock()
    stage3_idx = 0

    async def smart_llm_response(**kwargs):
        nonlocal stage3_idx
        prompt = kwargs.get("prompt", "")
        system_prompt = kwargs.get("system_prompt", "")

        # Stage 1 batch
        if "has_pain_point" in prompt or "opportunity signal" in prompt.lower():
            return STAGE1_BATCH_RESPONSE

        # Stage 2c: cluster naming
        if "name" in system_prompt.lower() and "cluster" in system_prompt.lower():
            return json.dumps({"clusters": [{"index": 0, "title": "Simple CRM for Solo Founders", "summary": "Multiple solopreneurs frustrated with enterprise CRM tools."}]})

        # Stage 2d: cluster review/merge
        if "review" in system_prompt.lower() or "merge" in system_prompt.lower():
            return json.dumps({"merge_groups": [], "titles": {}})

        # Stage 3: deep analysis
        if "deep analysis" in system_prompt.lower() or "analyze this opportunity" in system_prompt.lower() or "preference_match_score" in prompt:
            idx = stage3_idx
            stage3_idx += 1
            if idx < len(STAGE3_RESPONSES):
                return STAGE3_RESPONSES[idx]
            return STAGE3_RESPONSES[0]

        # Stage 4: report generation
        if "briefing" in system_prompt.lower() or "report" in system_prompt.lower() or "daily" in system_prompt.lower():
            return STAGE4_RESPONSE

        # Default fallback
        return json.dumps({})

    mock_llm.analyze.side_effect = smart_llm_response

    # Setup mock collector that returns our test posts
    mock_collector = AsyncMock()
    mock_collector.collect.return_value = MOCK_REDDIT_POSTS

    # Setup mock repos
    mock_raw_post_repo = AsyncMock()
    mock_raw_post_repo.upsert_posts.return_value = 5

    mock_opportunity_repo = AsyncMock()
    mock_opportunity_repo.get_recent_titles.return_value = []
    saved_opps = []
    for i in range(2):
        m = MagicMock()
        m.id = uuid.uuid4()
        saved_opps.append(m)
    mock_opportunity_repo.create_many.return_value = saved_opps

    mock_report_repo = AsyncMock()
    mock_report = MagicMock()
    mock_report.id = uuid.uuid4()
    mock_report_repo.create.return_value = mock_report

    mock_session = _make_mock_session()
    mock_source_repo = AsyncMock()
    mock_source_repo.session = mock_session
    mock_source = MagicMock()
    mock_source.platform = "reddit"
    mock_source.identifier = "SaaS"
    mock_source.config = {"hot_limit": 50, "new_limit": 30}
    mock_source_repo.list_all_active_sources.return_value = [mock_source]

    mock_preference_repo = AsyncMock()
    mock_preference_repo.get_current.return_value = None  # No preference yet

    # Build pipeline with real analyzers but mocked LLM.
    # Use a mock embedding that clusters CRM posts together.
    mock_embedding = _make_mock_embedding(3)

    pipeline = AnalysisPipeline(
        collectors={"reddit": mock_collector},
        rough_filter=RoughFilter(llm=mock_llm),
        clusterer=OpportunityClusterer(llm=mock_llm, embedding=mock_embedding),
        deep_analyzer=DeepAnalyzer(llm=mock_llm),
        report_generator=ReportGenerator(llm=mock_llm),
        raw_post_repo=mock_raw_post_repo,
        opportunity_repo=mock_opportunity_repo,
        report_repo=mock_report_repo,
        source_repo=mock_source_repo,
        preference_repo=mock_preference_repo,
    )

    # Run the pipeline for a specific user
    result = await pipeline.run(user_id=TEST_USER_ID)

    # ---- Assertions ----

    # Pipeline should succeed
    assert result["status"] == "success"

    # Should have scanned all 5 posts (collector returned 5)
    assert result["posts_scanned"] == 5

    # Stage 1: LLM marked 3 out of 5 as having pain points
    assert result["posts_filtered"] == 3

    # Stage 2: HAC clusters the 3 posts (CRM posts together, invoice separate)
    # The exact cluster count depends on HAC threshold but should be >= 1
    assert result["clusters"] >= 1

    # Stage 3: produces one opportunity per cluster
    assert result["opportunities"] >= 1

    # Verify repos were called correctly
    mock_raw_post_repo.upsert_posts.assert_called_once()
    mock_opportunity_repo.create_many.assert_called_once()

    # Check the opportunities that were saved
    saved_opp_dicts = mock_opportunity_repo.create_many.call_args[0][0]
    assert len(saved_opp_dicts) >= 1

    # Check that source_posts are tracked
    for opp_dict in saved_opp_dicts:
        assert "source_posts" in opp_dict
        assert len(opp_dict["source_posts"]) > 0

    # Report should be created
    mock_report_repo.create.assert_called_once()


@pytest.mark.anyio
async def test_pipeline_with_preference_injection():
    """Test that user preference profile is properly injected into deep analysis."""
    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = [
        # Stage 1: 1 post -> 1 batch call
        json.dumps({"results": [{"index": 0, "has_pain_point": True, "keywords": ["test"], "pain_type": "tooling_gap", "opportunity_score": 3}]}),
        # Stage 2: skipped for <= 2 posts (each becomes its own cluster)
        # Stage 3 Phase 1: quick_score for 1 cluster
        json.dumps({"quick_score": 70, "reason": "Strong pain signal"}),
        # Stage 3 Phase 2: deep analysis for 1 cluster
        json.dumps({
            "title": "Test Opp", "one_liner": "Test", "category": "devtools",
            "pain_description": "Test", "user_voices": [], "pain_frequency": "daily",
            "pain_severity": "painful", "demand_evidence": {}, "target_user": "Devs",
            "market_size_hint": "N/A", "willingness_to_pay": "N/A",
            "competitors": [], "competitive_landscape": "blue_ocean",
            "moat_possibility": "N/A", "technical_complexity": "low",
            "suggested_approach": "N/A", "mvp_scope": "N/A", "estimated_effort": "days",
            "key_risks": "N/A", "monetization_model": "freemium",
            "pricing_reference": "N/A", "revenue_potential": "N/A",
            "pain_score": 7.0, "market_score": 5.0, "feasibility_score": 8.0,
            "competition_score": 9.0, "preference_match_score": 8.0,
            "overall_score": 72.5, "verdict": "worth_considering"
        }),
        # Stage 4: 1 call
        json.dumps({"briefing": "Summary with trends and analysis."}),
    ]

    mock_collector = AsyncMock()
    mock_collector.collect.return_value = [
        CollectedPost(
            source="reddit", source_id="t3_test", community="test",
            title="Frustrated with X", content="Details...", top_comments=[],
            url="http://test.com", score=50, num_comments=10,
            author="tester", posted_at=1700000000.0,
        )
    ]

    mock_session = _make_mock_session()
    mock_source_repo = AsyncMock()
    mock_source_repo.session = mock_session
    source = MagicMock()
    source.platform = "reddit"
    source.identifier = "test"
    source.config = {}
    mock_source_repo.list_all_active_sources.return_value = [source]

    # Setup preference with merged profile
    mock_preference_repo = AsyncMock()
    pref = MagicMock()
    pref.merged_profile = "I am an indie developer who prefers devtools and CLI applications. I avoid social media products."
    pref.user_stated_profile = None
    pref.narrative_summary = None
    mock_preference_repo.get_current.return_value = pref

    saved_opp = MagicMock()
    saved_opp.id = uuid.uuid4()
    mock_opp_repo = AsyncMock()
    mock_opp_repo.create_many.return_value = [saved_opp]
    mock_opp_repo.get_recent_titles.return_value = []

    mock_report = MagicMock()
    mock_report.id = uuid.uuid4()
    mock_report_repo = AsyncMock()
    mock_report_repo.create.return_value = mock_report

    pipeline = AnalysisPipeline(
        collectors={"reddit": mock_collector},
        rough_filter=RoughFilter(llm=mock_llm),
        clusterer=OpportunityClusterer(llm=mock_llm, embedding=AsyncMock()),
        deep_analyzer=DeepAnalyzer(llm=mock_llm),
        report_generator=ReportGenerator(llm=mock_llm),
        raw_post_repo=AsyncMock(upsert_posts=AsyncMock(return_value=1)),
        opportunity_repo=mock_opp_repo,
        report_repo=mock_report_repo,
        source_repo=mock_source_repo,
        preference_repo=mock_preference_repo,
    )

    result = await pipeline.run(user_id=TEST_USER_ID)
    assert result["status"] == "success"

    # With 1 post, Stage 2 clustering is skipped (<=2 posts, no LLM call).
    # Stage 3 uses max_deep_analyze=30, so Phase 1 (quick_score) runs first.
    # LLM calls: 1 (Stage 1 batch) + 1 (Stage 3 quick_score) + 1 (Stage 3 deep) + 1 (Stage 4) = 4
    assert mock_llm.analyze.call_count == 4

    # Verify that the preference profile was passed to Stage 3 deep analysis.
    # Stage 3 deep analysis is the 3rd LLM call (index 2):
    #   index 0 = Stage 1 batch, index 1 = quick_score, index 2 = deep analysis
    stage3_call = mock_llm.analyze.call_args_list[2]
    prompt_text = stage3_call[1]["prompt"]
    assert "indie developer" in prompt_text
    assert "devtools" in prompt_text


@pytest.mark.anyio
async def test_pipeline_no_active_sources():
    """Test that the pipeline handles having no active sources gracefully."""
    mock_llm = AsyncMock()

    mock_source_repo = AsyncMock()
    mock_source_repo.list_all_active_sources.return_value = []

    pipeline = AnalysisPipeline(
        collectors={"reddit": AsyncMock()},
        rough_filter=RoughFilter(llm=mock_llm),
        clusterer=OpportunityClusterer(llm=mock_llm, embedding=AsyncMock()),
        deep_analyzer=DeepAnalyzer(llm=mock_llm),
        report_generator=ReportGenerator(llm=mock_llm),
        raw_post_repo=AsyncMock(),
        opportunity_repo=AsyncMock(),
        report_repo=AsyncMock(),
        source_repo=mock_source_repo,
        preference_repo=AsyncMock(),
    )

    result = await pipeline.run()
    assert result["status"] == "no_sources"
    # LLM should not have been called at all
    assert mock_llm.analyze.call_count == 0


@pytest.mark.anyio
async def test_pipeline_no_pain_points_found():
    """Test that the pipeline handles the case where no posts have pain points."""
    mock_llm = AsyncMock()
    # Stage 1: all posts rejected (batch mode)
    mock_llm.analyze.side_effect = [
        json.dumps({"results": [
            {"index": 0, "has_pain_point": False, "keywords": [], "pain_type": "", "opportunity_score": 0},
            {"index": 1, "has_pain_point": False, "keywords": [], "pain_type": "", "opportunity_score": 0},
        ]}),
        # Stage 4: report for zero opportunities (called when no pain points)
        json.dumps({"briefing": "No opportunities found today."}),
    ]

    mock_collector = AsyncMock()
    mock_collector.collect.return_value = [
        CollectedPost(
            source="reddit", source_id="t3_a", community="test",
            title="General discussion", content="Nothing special here.",
            top_comments=[], url="http://test.com/a",
            score=10, num_comments=3, author="user_a", posted_at=1700000000.0,
        ),
        CollectedPost(
            source="reddit", source_id="t3_b", community="test",
            title="Another post", content="Also nothing actionable.",
            top_comments=[], url="http://test.com/b",
            score=20, num_comments=5, author="user_b", posted_at=1700000100.0,
        ),
    ]

    mock_session = _make_mock_session()
    mock_source_repo = AsyncMock()
    mock_source_repo.session = mock_session
    source = MagicMock()
    source.platform = "reddit"
    source.identifier = "test"
    source.config = {}
    mock_source_repo.list_all_active_sources.return_value = [source]

    mock_report = MagicMock()
    mock_report.id = uuid.uuid4()
    mock_report_repo = AsyncMock()
    mock_report_repo.create.return_value = mock_report

    mock_opp_repo = AsyncMock()
    mock_opp_repo.get_recent_titles.return_value = []

    mock_preference_repo = AsyncMock()
    mock_preference_repo.get_current.return_value = None

    pipeline = AnalysisPipeline(
        collectors={"reddit": mock_collector},
        rough_filter=RoughFilter(llm=mock_llm),
        clusterer=OpportunityClusterer(llm=mock_llm, embedding=AsyncMock()),
        deep_analyzer=DeepAnalyzer(llm=mock_llm),
        report_generator=ReportGenerator(llm=mock_llm),
        raw_post_repo=AsyncMock(upsert_posts=AsyncMock(return_value=2)),
        opportunity_repo=mock_opp_repo,
        report_repo=mock_report_repo,
        source_repo=mock_source_repo,
        preference_repo=mock_preference_repo,
    )

    result = await pipeline.run(user_id=TEST_USER_ID)
    assert result["status"] == "no_clusters"
    assert result["posts_scanned"] == 2

    # Stage 1 uses batch mode (1 LLM call for all posts).
    # No pain points found, so no clusters, and report generator uses
    # a static template (no LLM call). Total: 1 LLM call.
    assert mock_llm.analyze.call_count == 1
