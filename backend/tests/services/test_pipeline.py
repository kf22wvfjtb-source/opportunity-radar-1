import pytest
import uuid
import time
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.pipeline import AnalysisPipeline
from app.collectors.base import CollectedPost
from app.analyzers.stage2_cluster import OpportunityCluster

_TEST_USER_ID = uuid.uuid4()


def _make_mock_user(user_id=None, language="en"):
    user = MagicMock()
    user.id = user_id or _TEST_USER_ID
    user.language = language
    user.is_active = True
    return user


def _make_mock_source(identifier="SaaS", platform="reddit"):
    source = MagicMock()
    source.platform = platform
    source.identifier = identifier
    source.config = {"hot_limit": 50, "new_limit": 30}
    return source


def _make_collected_post(source_id="t3_abc"):
    return CollectedPost(
        source="reddit",
        source_id=source_id,
        community="SaaS",
        title="Frustrated with tools",
        content="Everything is terrible",
        top_comments=[{"author": "u1", "body": "Same", "score": 10}],
        url="https://reddit.com/r/SaaS/abc",
        score=100,
        num_comments=20,
        author="testuser",
        posted_at=1700000000.0,
    )


def _make_pipeline(**overrides):
    """Create a pipeline with all mocked dependencies."""
    mock_collector = AsyncMock()
    defaults = {
        "collectors": {"reddit": mock_collector},
        "rough_filter": AsyncMock(),
        "clusterer": AsyncMock(),
        "deep_analyzer": AsyncMock(),
        "report_generator": AsyncMock(),
        "raw_post_repo": AsyncMock(),
        "opportunity_repo": AsyncMock(),
        "report_repo": AsyncMock(),
        "source_repo": AsyncMock(),
        "preference_repo": AsyncMock(),
    }
    defaults.update(overrides)
    # Keep a reference to the mock collector for assertion convenience
    defaults["_mock_collector"] = defaults["collectors"].get("reddit", mock_collector)
    return AnalysisPipeline(**{k: v for k, v in defaults.items() if not k.startswith("_")}), defaults


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_full_pipeline_success(mock_user_repo_cls):
    mock_user = _make_mock_user()
    mock_user_repo = AsyncMock()
    mock_user_repo.list_active.return_value = [mock_user]
    mock_user_repo.get_by_id.return_value = mock_user
    mock_user_repo_cls.return_value = mock_user_repo

    pipeline, mocks = _make_pipeline()

    # Setup mocks
    mocks["source_repo"].list_all_active_sources.return_value = [_make_mock_source()]
    mocks["_mock_collector"].collect.return_value = [_make_collected_post()]
    mocks["raw_post_repo"].upsert_posts.return_value = 1
    mocks["rough_filter"].filter_batch.return_value = [
        {
            "source_id": "t3_abc",
            "title": "Frustrated",
            "content": "body",
            "top_comments": [],
            "filter_keywords": ["frustrated"],
        }
    ]
    mocks["clusterer"].cluster.return_value = [
        OpportunityCluster(
            title="Test Opp", summary="Test", post_indices=[0], posts=[{}]
        )
    ]
    mocks["deep_analyzer"].analyze_all.return_value = [
        {"title": "Test Opp", "overall_score": 75.0}
    ]

    saved_opp = MagicMock()
    saved_opp.id = uuid.uuid4()
    mocks["opportunity_repo"].create_many.return_value = [saved_opp]

    saved_report = MagicMock()
    saved_report.id = uuid.uuid4()
    mocks["report_repo"].create.return_value = saved_report
    mocks["report_generator"].generate.return_value = {
        "report_date": "2026-02-26",
        "briefing": "Summary",
        "high_priority_ids": [],
        "notable_ids": [],
        "low_priority_ids": [],
        "funnel_stats": {"total_posts": 1, "stage1_passed": 1, "clusters_formed": 1, "opportunities": 0, "platform_count": 1},
        "stats": {},
    }
    mocks["preference_repo"].get_current.return_value = None

    result = await pipeline.run()

    assert result["status"] == "success"
    assert result["posts_scanned"] == 1
    # Per-user results are nested under user_results
    user_result = result["user_results"][0]
    assert user_result["status"] == "success"
    assert user_result["opportunities"] == 1

    # Verify all stages were called
    mocks["source_repo"].list_all_active_sources.assert_called_once()
    mocks["_mock_collector"].collect.assert_called_once()
    mocks["raw_post_repo"].upsert_posts.assert_called_once()
    mocks["rough_filter"].filter_batch.assert_called_once()
    mocks["clusterer"].cluster.assert_called_once()
    mocks["deep_analyzer"].analyze_all.assert_called_once()
    mocks["report_generator"].generate.assert_called_once()
    mocks["opportunity_repo"].create_many.assert_called_once()
    mocks["report_repo"].create.assert_called_once()


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_pipeline_no_sources(mock_user_repo_cls):
    mock_user_repo_cls.return_value = AsyncMock()

    pipeline, mocks = _make_pipeline()
    mocks["source_repo"].list_all_active_sources.return_value = []

    result = await pipeline.run()

    assert result["status"] == "no_sources"
    mocks["_mock_collector"].collect.assert_not_called()


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_pipeline_no_posts_collected(mock_user_repo_cls):
    mock_user = _make_mock_user()
    mock_user_repo = AsyncMock()
    mock_user_repo.list_active.return_value = [mock_user]
    mock_user_repo.get_by_id.return_value = mock_user
    mock_user_repo_cls.return_value = mock_user_repo

    pipeline, mocks = _make_pipeline()
    mocks["source_repo"].list_all_active_sources.return_value = [_make_mock_source()]
    mocks["_mock_collector"].collect.return_value = []

    saved_report = MagicMock()
    saved_report.id = uuid.uuid4()
    mocks["report_repo"].create.return_value = saved_report
    mocks["report_generator"].generate.return_value = {
        "report_date": "2026-02-26",
        "briefing": "No posts",
        "high_priority_ids": [],
        "notable_ids": [],
        "low_priority_ids": [],
        "funnel_stats": {"total_posts": 0, "stage1_passed": 0, "clusters_formed": 0, "opportunities": 0, "platform_count": 0},
        "stats": {},
    }

    result = await pipeline.run()
    # No posts collected → empty clusters → per-user stage returns no_clusters
    assert result["status"] == "success"
    assert result["user_results"][0]["status"] == "no_clusters"


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_pipeline_no_pain_points_after_filter(mock_user_repo_cls):
    mock_user = _make_mock_user()
    mock_user_repo = AsyncMock()
    mock_user_repo.list_active.return_value = [mock_user]
    mock_user_repo.get_by_id.return_value = mock_user
    mock_user_repo_cls.return_value = mock_user_repo

    pipeline, mocks = _make_pipeline()
    mocks["source_repo"].list_all_active_sources.return_value = [_make_mock_source()]
    mocks["_mock_collector"].collect.return_value = [_make_collected_post()]
    mocks["raw_post_repo"].upsert_posts.return_value = 1
    mocks["rough_filter"].filter_batch.return_value = []  # Nothing passes filter

    saved_report = MagicMock()
    saved_report.id = uuid.uuid4()
    mocks["report_repo"].create.return_value = saved_report
    mocks["report_generator"].generate.return_value = {
        "report_date": "2026-02-26",
        "briefing": "No opportunities",
        "high_priority_ids": [],
        "notable_ids": [],
        "low_priority_ids": [],
        "funnel_stats": {"total_posts": 1, "stage1_passed": 0, "clusters_formed": 0, "opportunities": 0, "platform_count": 1},
        "stats": {},
    }

    result = await pipeline.run()
    # No posts pass filter → empty clusters → per-user stage returns no_clusters
    assert result["status"] == "success"
    assert result["user_results"][0]["status"] == "no_clusters"
    mocks["clusterer"].cluster.assert_not_called()


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_pipeline_injects_preference_profile(mock_user_repo_cls):
    mock_user = _make_mock_user()
    mock_user_repo = AsyncMock()
    mock_user_repo.list_active.return_value = [mock_user]
    mock_user_repo.get_by_id.return_value = mock_user
    mock_user_repo_cls.return_value = mock_user_repo

    pipeline, mocks = _make_pipeline()
    mocks["source_repo"].list_all_active_sources.return_value = [_make_mock_source()]
    mocks["_mock_collector"].collect.return_value = [_make_collected_post()]
    mocks["raw_post_repo"].upsert_posts.return_value = 1
    mocks["rough_filter"].filter_batch.return_value = [
        {
            "source_id": "t3_abc",
            "title": "Test",
            "content": "",
            "top_comments": [],
            "filter_keywords": [],
        }
    ]
    mocks["clusterer"].cluster.return_value = [
        OpportunityCluster(title="T", summary="S", post_indices=[0], posts=[{}])
    ]
    mocks["deep_analyzer"].analyze_all.return_value = [
        {"title": "T", "overall_score": 50}
    ]

    saved_opp = MagicMock()
    saved_opp.id = uuid.uuid4()
    mocks["opportunity_repo"].create_many.return_value = [saved_opp]
    saved_report = MagicMock()
    saved_report.id = uuid.uuid4()
    mocks["report_repo"].create.return_value = saved_report
    mocks["report_generator"].generate.return_value = {
        "report_date": "2026-02-26",
        "briefing": "S",
        "high_priority_ids": [],
        "notable_ids": [],
        "low_priority_ids": [],
        "funnel_stats": {"total_posts": 1, "stage1_passed": 1, "clusters_formed": 1, "opportunities": 0, "platform_count": 1},
        "stats": {},
    }

    # Setup preference
    pref = MagicMock()
    pref.merged_profile = "I like devtools"
    mocks["preference_repo"].get_current.return_value = pref

    await pipeline.run()

    # Verify preference was passed to deep analyzer
    mocks["deep_analyzer"].analyze_all.assert_called_once()
    call_kwargs = mocks["deep_analyzer"].analyze_all.call_args[1]
    assert call_kwargs["preference_profile"] == "I like devtools"


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_pipeline_handles_collector_error(mock_user_repo_cls):
    mock_user = _make_mock_user()
    mock_user_repo = AsyncMock()
    mock_user_repo.list_active.return_value = [mock_user]
    mock_user_repo.get_by_id.return_value = mock_user
    mock_user_repo_cls.return_value = mock_user_repo

    pipeline, mocks = _make_pipeline()
    mocks["source_repo"].list_all_active_sources.return_value = [
        _make_mock_source("SaaS"),
        _make_mock_source("webdev"),
    ]
    # First source fails, second succeeds
    mocks["_mock_collector"].collect.side_effect = [
        Exception("Reddit API error"),
        [_make_collected_post("t3_xyz")],
    ]
    mocks["raw_post_repo"].upsert_posts.return_value = 1
    mocks["rough_filter"].filter_batch.return_value = [
        {
            "source_id": "t3_xyz",
            "title": "T",
            "content": "",
            "top_comments": [],
            "filter_keywords": [],
        }
    ]
    mocks["clusterer"].cluster.return_value = [
        OpportunityCluster(title="T", summary="S", post_indices=[0], posts=[{}])
    ]
    mocks["deep_analyzer"].analyze_all.return_value = [
        {"title": "T", "overall_score": 50}
    ]
    saved_opp = MagicMock()
    saved_opp.id = uuid.uuid4()
    mocks["opportunity_repo"].create_many.return_value = [saved_opp]
    saved_report = MagicMock()
    saved_report.id = uuid.uuid4()
    mocks["report_repo"].create.return_value = saved_report
    mocks["report_generator"].generate.return_value = {
        "report_date": "2026-02-26",
        "briefing": "S",
        "high_priority_ids": [],
        "notable_ids": [],
        "low_priority_ids": [],
        "funnel_stats": {"total_posts": 1, "stage1_passed": 1, "clusters_formed": 1, "opportunities": 0, "platform_count": 1},
        "stats": {},
    }
    mocks["preference_repo"].get_current.return_value = None

    result = await pipeline.run()

    # Should succeed with posts from the working source
    assert result["status"] == "success"
    assert result["posts_scanned"] == 1


class TestComputeDataSignals:
    """Tests for AnalysisPipeline._compute_data_signals()."""

    def test_basic_data_signals(self):
        """3 posts across 2 platforms, verify all computed fields."""
        pipeline, _ = _make_pipeline()

        now_ts = time.time()
        two_days_ago = now_ts - 2 * 86400
        four_days_ago = now_ts - 4 * 86400

        cluster = OpportunityCluster(
            title="Test Cluster",
            summary="Summary",
            post_indices=[0, 1, 2],
            posts=[
                {
                    "source": "reddit",
                    "score": 150,
                    "num_comments": 30,
                    "pain_type": "willingness_to_pay",
                    "posted_at": two_days_ago,
                },
                {
                    "source": "reddit",
                    "score": 50,
                    "num_comments": 10,
                    "pain_type": "frustration",
                    "posted_at": four_days_ago,
                },
                {
                    "source": "hackernews",
                    "score": 200,
                    "num_comments": 45,
                    "pain_type": "willingness_to_pay",
                    "posted_at": now_ts,
                },
            ],
        )

        signals = pipeline._compute_data_signals(cluster)

        assert signals["post_count"] == 3
        assert signals["total_upvotes"] == 400
        assert signals["total_comments"] == 85
        assert signals["platform_count"] == 2
        assert signals["platforms"] == {"reddit": 2, "hackernews": 1}
        assert signals["has_willingness_to_pay"] is True
        assert signals["pay_signal_count"] == 2
        assert signals["max_single_post_score"] == 200
        # avg_post_age_days: (2 + 4 + 0) / 3 = 2.0
        assert abs(signals["avg_post_age_days"] - 2.0) < 0.5

    def test_data_signals_no_pay_signals(self):
        """Post with non-pay pain_type should have pay signals as false/0."""
        pipeline, _ = _make_pipeline()

        cluster = OpportunityCluster(
            title="No Pay",
            summary="S",
            post_indices=[0],
            posts=[
                {
                    "source": "reddit",
                    "score": 80,
                    "num_comments": 15,
                    "pain_type": "frustration",
                    "posted_at": time.time() - 86400,
                },
            ],
        )

        signals = pipeline._compute_data_signals(cluster)

        assert signals["has_willingness_to_pay"] is False
        assert signals["pay_signal_count"] == 0
        assert signals["post_count"] == 1
        assert signals["total_upvotes"] == 80
        assert signals["max_single_post_score"] == 80

    def test_data_signals_missing_fields(self):
        """Post with missing score/num_comments should default to 0."""
        pipeline, _ = _make_pipeline()

        cluster = OpportunityCluster(
            title="Missing Fields",
            summary="S",
            post_indices=[0],
            posts=[
                {
                    "source": "reddit",
                    # no score, no num_comments, no pain_type, no posted_at
                },
            ],
        )

        signals = pipeline._compute_data_signals(cluster)

        assert signals["post_count"] == 1
        assert signals["total_upvotes"] == 0
        assert signals["total_comments"] == 0
        assert signals["platform_count"] == 1
        assert signals["has_willingness_to_pay"] is False
        assert signals["pay_signal_count"] == 0
        assert signals["max_single_post_score"] == 0
        assert signals["avg_post_age_days"] is None

    def test_data_signals_avg_post_age(self):
        """Verify age calculation with both float timestamps and datetime objects."""
        pipeline, _ = _make_pipeline()

        now = datetime.now(timezone.utc)
        three_days_ago_dt = now - timedelta(days=3)
        six_days_ago_ts = (now - timedelta(days=6)).timestamp()

        cluster = OpportunityCluster(
            title="Age Test",
            summary="S",
            post_indices=[0, 1],
            posts=[
                {
                    "source": "reddit",
                    "score": 10,
                    "num_comments": 2,
                    "posted_at": three_days_ago_dt,  # datetime object
                },
                {
                    "source": "hackernews",
                    "score": 20,
                    "num_comments": 5,
                    "posted_at": six_days_ago_ts,  # float timestamp
                },
            ],
        )

        signals = pipeline._compute_data_signals(cluster)

        # avg_post_age_days: (3 + 6) / 2 = 4.5
        assert abs(signals["avg_post_age_days"] - 4.5) < 0.5


class TestVerifyUserVoices:
    """Tests for AnalysisPipeline._verify_user_voices()."""

    def _make_cluster_with_posts(self, posts=None):
        """Create an OpportunityCluster with rich posts for voice verification."""
        if posts is None:
            posts = [
                {
                    "source": "reddit",
                    "source_id": "t3_abc",
                    "title": "Frustrated with deployment tools",
                    "content": "I spent 3 hours trying to deploy my app and nothing worked. The documentation is awful and the CLI keeps crashing.",
                    "url": "https://reddit.com/r/webdev/abc",
                    "score": 120,
                    "num_comments": 30,
                    "top_comments": [
                        {"author": "dev1", "body": "Same experience here, I switched to Railway and never looked back", "score": 45},
                        {"author": "dev2", "body": "The worst part is their support team takes days to respond", "score": 22},
                    ],
                },
                {
                    "source": "hackernews",
                    "source_id": "hn_123",
                    "title": "Deploy tools are broken",
                    "content": "Every deploy tool I try has the same problems. Slow builds, confusing configs, and poor error messages.",
                    "url": "https://news.ycombinator.com/item?id=123",
                    "score": 85,
                    "num_comments": 15,
                    "top_comments": [
                        {"author": "hn_user", "body": "Have you tried using Docker? It solves most of these issues", "score": 10},
                    ],
                },
            ]
        return OpportunityCluster(
            title="Deployment Tool Frustrations",
            summary="Users frustrated with deployment",
            post_indices=[0, 1],
            posts=posts,
        )

    def test_verified_when_quote_in_content(self):
        """Quote that is a substring of post content should be verified: True."""
        pipeline, _ = _make_pipeline()
        cluster = self._make_cluster_with_posts()

        opp = {
            "title": "Deploy Tool",
            "user_voices": [
                {
                    "quote": "I spent 3 hours trying to deploy my app",
                    "source_index": 0,
                    "context": "Developer frustrated with deployment",
                },
            ],
        }

        result = pipeline._verify_user_voices(opp, cluster)

        assert result["user_voices"][0]["verified"] is True

    def test_not_verified_when_fabricated(self):
        """Quote not found in any post should be verified: False."""
        pipeline, _ = _make_pipeline()
        cluster = self._make_cluster_with_posts()

        opp = {
            "title": "Deploy Tool",
            "user_voices": [
                {
                    "quote": "This product changed my life and I would pay anything for it",
                    "source_index": 0,
                    "context": "Happy customer",
                },
            ],
        }

        result = pipeline._verify_user_voices(opp, cluster)

        assert result["user_voices"][0]["verified"] is False

    def test_verified_in_comments(self):
        """Quote found in top_comments should be verified: True."""
        pipeline, _ = _make_pipeline()
        cluster = self._make_cluster_with_posts()

        opp = {
            "title": "Deploy Tool",
            "user_voices": [
                {
                    "quote": "I switched to Railway and never looked back",
                    "source_index": 0,
                    "context": "User recommending alternative",
                },
            ],
        }

        result = pipeline._verify_user_voices(opp, cluster)

        assert result["user_voices"][0]["verified"] is True

    def test_source_url_injected_from_post(self):
        """source_url should be set from the post's URL based on source_index."""
        pipeline, _ = _make_pipeline()
        cluster = self._make_cluster_with_posts()

        opp = {
            "title": "Deploy Tool",
            "user_voices": [
                {
                    "quote": "I spent 3 hours trying to deploy my app",
                    "source_index": 0,
                    "context": "Developer frustrated",
                },
                {
                    "quote": "Slow builds, confusing configs, and poor error messages",
                    "source_index": 1,
                    "context": "Common complaints",
                },
            ],
        }

        result = pipeline._verify_user_voices(opp, cluster)

        assert result["user_voices"][0]["source_url"] == "https://reddit.com/r/webdev/abc"
        assert result["user_voices"][1]["source_url"] == "https://news.ycombinator.com/item?id=123"

    def test_handles_string_voices_gracefully(self):
        """Legacy format: user_voices might be plain strings, should convert to dict."""
        pipeline, _ = _make_pipeline()
        cluster = self._make_cluster_with_posts()

        opp = {
            "title": "Deploy Tool",
            "user_voices": [
                "I spent 3 hours trying to deploy my app",
                "This is a completely fabricated quote that does not exist anywhere",
            ],
        }

        result = pipeline._verify_user_voices(opp, cluster)

        # Both should be converted to dicts
        assert isinstance(result["user_voices"][0], dict)
        assert isinstance(result["user_voices"][1], dict)
        assert result["user_voices"][0]["quote"] == "I spent 3 hours trying to deploy my app"
        assert result["user_voices"][0]["verified"] is True
        assert result["user_voices"][1]["verified"] is False

    def test_empty_voices_returns_unchanged(self):
        """Empty list stays empty."""
        pipeline, _ = _make_pipeline()
        cluster = self._make_cluster_with_posts()

        opp = {"title": "Deploy Tool", "user_voices": []}

        result = pipeline._verify_user_voices(opp, cluster)

        assert result["user_voices"] == []

    def test_none_voices_returns_unchanged(self):
        """None stays None."""
        pipeline, _ = _make_pipeline()
        cluster = self._make_cluster_with_posts()

        opp = {"title": "Deploy Tool", "user_voices": None}

        result = pipeline._verify_user_voices(opp, cluster)

        assert result["user_voices"] is None


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_shared_stages_run_evidence_extraction(mock_user_repo_cls):
    """Shared stages should run Step 1 evidence extraction."""
    mock_user_repo_cls.return_value = AsyncMock()

    evidence_extractor = AsyncMock()
    evidence_extractor.extract_all.return_value = [
        {"pain_points": [{"description": "Test pain"}], "user_quotes": []}
    ]

    market_researcher = AsyncMock()
    market_researcher.research_all.return_value = [
        {"competitors": [], "pricing_landscape": "N/A"}
    ]

    pipeline, mocks = _make_pipeline(
        evidence_extractor=evidence_extractor,
        market_researcher=market_researcher,
    )
    mocks["source_repo"].list_all_active_sources.return_value = [_make_mock_source()]
    mocks["_mock_collector"].collect.return_value = [_make_collected_post()]
    mocks["raw_post_repo"].upsert_posts.return_value = 1
    mocks["rough_filter"].filter_batch.return_value = [
        {"source_id": "t3_abc", "title": "Test", "content": "body",
         "top_comments": [], "filter_keywords": []}
    ]
    mocks["clusterer"].cluster.return_value = [
        OpportunityCluster(
            title="Test Opp", summary="Test", post_indices=[0, 1],
            posts=[{"source": "reddit", "title": "A"}, {"source": "hn", "title": "B"}],
        )
    ]

    result = await pipeline.run_shared_stages()

    assert result is not None
    assert result.evidence_results is not None
    assert len(result.evidence_results) == 1
    evidence_extractor.extract_all.assert_called_once()


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_shared_stages_run_market_research_all_deep(mock_user_repo_cls):
    """Shared stages should run Step 2 market research with all clusters as deep."""
    mock_user_repo_cls.return_value = AsyncMock()

    evidence_extractor = AsyncMock()
    evidence_extractor.extract_all.return_value = [
        {"pain_points": [], "mentioned_tools": [], "urls_shared": []}
    ]
    market_researcher = AsyncMock()
    market_researcher.research_all.return_value = [
        {"competitors": [{"name": "Rival"}], "pricing_landscape": "$10/mo"}
    ]

    pipeline, mocks = _make_pipeline(
        evidence_extractor=evidence_extractor,
        market_researcher=market_researcher,
    )
    mocks["source_repo"].list_all_active_sources.return_value = [_make_mock_source()]
    mocks["_mock_collector"].collect.return_value = [_make_collected_post()]
    mocks["raw_post_repo"].upsert_posts.return_value = 1
    mocks["rough_filter"].filter_batch.return_value = [
        {"source_id": "t3_abc", "title": "Test", "content": "body",
         "top_comments": [], "filter_keywords": []}
    ]
    mocks["clusterer"].cluster.return_value = [
        OpportunityCluster(
            title="Opp", summary="Sum", post_indices=[0, 1],
            posts=[{"source": "reddit", "title": "A"}, {"source": "hn", "title": "B"}],
        )
    ]

    result = await pipeline.run_shared_stages()

    assert result is not None
    assert result.research_results is not None
    assert len(result.research_results) == 1
    market_researcher.research_all.assert_called_once()

    # Verify all clusters are marked as deep
    call_args = market_researcher.research_all.call_args
    research_items = call_args[0][0]
    assert all(item["is_deep"] is True for item in research_items)


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_per_user_uses_shared_evidence_research(mock_user_repo_cls):
    """Per-user stages should use evidence/research from shared result, not recompute."""
    mock_user = _make_mock_user()
    mock_user_repo = AsyncMock()
    mock_user_repo.list_active.return_value = [mock_user]
    mock_user_repo.get_by_id.return_value = mock_user
    mock_user_repo_cls.return_value = mock_user_repo

    evidence_extractor = AsyncMock()
    market_researcher = AsyncMock()
    deep_synthesizer = AsyncMock()
    deep_synthesizer.synthesize_all.return_value = [
        {"title": "Opp", "overall_score": 7.0}
    ]

    pipeline, mocks = _make_pipeline(
        evidence_extractor=evidence_extractor,
        market_researcher=market_researcher,
        deep_synthesizer=deep_synthesizer,
    )

    cluster = OpportunityCluster(
        title="Opp", summary="Sum", post_indices=[0],
        posts=[{"source": "reddit", "title": "A", "source_id": "t3_abc"}],
    )
    shared_evidence = [{"pain_points": [{"description": "cached pain"}]}]
    shared_research = [{"competitors": [{"name": "CachedRival"}]}]

    from app.services.pipeline import SharedPipelineResult
    shared_result = SharedPipelineResult(
        filtered_posts=[{"source_id": "t3_abc"}],
        clusters=[cluster],
        total_scanned=100,
        source_breakdown={"reddit": 100},
        run_id=None,
        evidence_results=shared_evidence,
        research_results=shared_research,
    )

    mocks["preference_repo"].get_current.return_value = None

    saved_opp = MagicMock()
    saved_opp.id = uuid.uuid4()
    mocks["opportunity_repo"].create_many.return_value = [saved_opp]
    saved_report = MagicMock()
    saved_report.id = uuid.uuid4()
    mocks["report_repo"].create.return_value = saved_report
    mocks["report_generator"].generate.return_value = {
        "report_date": "2026-03-07",
        "briefing": "S",
        "high_priority_ids": [], "notable_ids": [], "low_priority_ids": [],
        "funnel_stats": {"total_posts": 100, "stage1_passed": 1, "clusters_formed": 1, "opportunities": 0, "platform_count": 1},
        "stats": {},
    }

    await pipeline.run_for_user(mock_user.id, shared_result)

    # Evidence extractor and market researcher should NOT be called in per-user
    evidence_extractor.extract_all.assert_not_called()
    market_researcher.research_all.assert_not_called()

    # Synthesizer should be called with the shared evidence/research
    deep_synthesizer.synthesize_all.assert_called_once()
    synth_items = deep_synthesizer.synthesize_all.call_args[0][0]
    assert synth_items[0]["evidence"] == shared_evidence[0]
    assert synth_items[0]["research"] == shared_research[0]


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_shared_stages_resume_loads_cached_evidence_research(mock_user_repo_cls):
    """Resuming from analyzing should load cached evidence/research from DB."""
    mock_user_repo_cls.return_value = AsyncMock()

    pipeline_run_repo = AsyncMock()
    evidence_extractor = AsyncMock()
    market_researcher = AsyncMock()

    pipeline, mocks = _make_pipeline(
        pipeline_run_repo=pipeline_run_repo,
        evidence_extractor=evidence_extractor,
        market_researcher=market_researcher,
    )

    cached_evidence = [{"pain_points": [{"description": "cached"}]}]
    cached_research = [{"competitors": [{"name": "Cached"}]}]
    cluster_data = [{"title": "Opp", "summary": "S", "post_indices": [0],
                     "posts": [{"source": "reddit", "title": "A"}],
                     "pain_type": "", "signal_score": 0.0}]

    existing_run = MagicMock()
    existing_run.status = "failed"
    existing_run.failed_stage = "analyzing"
    existing_run.posts_collected = 100
    existing_run.source_breakdown = {"reddit": 100}
    existing_run.stage2_clusters = cluster_data
    existing_run.shared_evidence = cached_evidence
    existing_run.shared_research = cached_research

    pipeline_run_repo.get_run.return_value = existing_run
    pipeline_run_repo.update_run = AsyncMock()
    mocks["raw_post_repo"].get_stage1_passed.return_value = []

    run_id = uuid.uuid4()
    result = await pipeline.run_shared_stages(resume_run_id=run_id)

    assert result is not None
    assert result.evidence_results == cached_evidence
    assert result.research_results == cached_research
    # Should NOT re-run evidence/research
    evidence_extractor.extract_all.assert_not_called()
    market_researcher.research_all.assert_not_called()


@pytest.mark.anyio
@patch("app.services.pipeline.UserRepo")
async def test_shared_stages_resume_from_researching(mock_user_repo_cls):
    """Resuming from researching should re-run evidence extraction and market research."""
    mock_user_repo_cls.return_value = AsyncMock()

    evidence_extractor = AsyncMock()
    evidence_extractor.extract_all.return_value = [
        {"pain_points": [{"description": "re-extracted"}]}
    ]
    market_researcher = AsyncMock()
    market_researcher.research_all.return_value = [
        {"competitors": [{"name": "Re-researched"}]}
    ]

    pipeline_run_repo = AsyncMock()

    pipeline, mocks = _make_pipeline(
        pipeline_run_repo=pipeline_run_repo,
        evidence_extractor=evidence_extractor,
        market_researcher=market_researcher,
    )

    cluster_data = [{"title": "Opp", "summary": "S", "post_indices": [0, 1],
                     "posts": [{"source": "reddit", "title": "A"},
                               {"source": "hn", "title": "B"}],
                     "pain_type": "", "signal_score": 10.0}]

    existing_run = MagicMock()
    existing_run.status = "failed"
    existing_run.failed_stage = "researching"
    existing_run.posts_collected = 100
    existing_run.source_breakdown = {"reddit": 100}
    existing_run.stage2_clusters = cluster_data
    existing_run.shared_evidence = None
    existing_run.shared_research = None

    pipeline_run_repo.get_run.return_value = existing_run
    pipeline_run_repo.update_run = AsyncMock()
    pipeline_run_repo.mark_stage_done = AsyncMock()
    pipeline_run_repo.mark_failed = AsyncMock()
    mocks["raw_post_repo"].get_stage1_passed.return_value = []

    run_id = uuid.uuid4()
    result = await pipeline.run_shared_stages(resume_run_id=run_id)

    assert result is not None
    assert result.evidence_results is not None
    assert result.research_results is not None
    # Should re-run evidence and research
    evidence_extractor.extract_all.assert_called_once()
    market_researcher.research_all.assert_called_once()
