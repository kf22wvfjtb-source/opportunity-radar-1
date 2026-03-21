import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import date

from app.services.pipeline import AnalysisPipeline, SharedPipelineResult


def _make_cluster(cluster_id=0, name="Test Cluster"):
    """Create a mock cluster object matching the Cluster dataclass interface."""
    cluster = MagicMock()
    cluster.cluster_id = cluster_id
    cluster.title = name
    cluster.posts = [{"id": "p1", "title": "Test post", "body": "test", "source": "reddit", "upvotes": 10, "comments": 5}]
    cluster.post_count = 1
    cluster.signal_score = 50.0
    return cluster


@pytest.mark.asyncio
async def test_run_for_public_creates_report_with_null_user_id():
    """run_for_public() should create opportunities and a report with user_id=None."""
    shared = SharedPipelineResult(
        filtered_posts=[{"id": "p1", "title": "Test post", "body": "test"}],
        clusters=[_make_cluster()],
        total_scanned=100,
        source_breakdown={"reddit": 50, "hn": 50},
        run_id=uuid.uuid4(),
        evidence_results=[{"cluster_id": 0, "evidence": {"user_voices": []}}],
        research_results=[{"cluster_id": 0, "research": {"competitors": []}}],
    )

    mock_deep_synthesizer = AsyncMock()
    mock_deep_synthesizer.synthesize_all.return_value = [
        {
            "title": "Test Opportunity",
            "one_liner": "A test opportunity",
            "category": "devtools",
            "overall_score": 7.5,
            "pain_score": 7.0,
            "market_score": 6.0,
            "feasibility_score": 7.0,
            "competition_score": 5.0,
            "timing_score": 6.0,
            "monetization_score": 5.0,
            "preference_match_score": 5.0,
            "status": "new",
        }
    ]

    mock_report_gen = AsyncMock()
    mock_report_gen.generate.return_value = {
        "briefing": "Today's market overview",
        "report_date": date.today(),
        "high_priority_ids": [],
        "notable_ids": [],
        "low_priority_ids": [],
        "trigger_type": "nightly",
    }

    mock_opp_repo = AsyncMock()
    created_opp = MagicMock()
    created_opp.id = uuid.uuid4()
    created_opp.overall_score = 7.5
    created_opp.title = "Test Opportunity"
    created_opp.data_signals = None
    mock_opp_repo.create_many.return_value = [created_opp]

    mock_report_repo = AsyncMock()
    mock_report_repo.create.return_value = MagicMock(id=uuid.uuid4())

    pipeline = AnalysisPipeline(
        collectors={},
        rough_filter=AsyncMock(),
        clusterer=AsyncMock(),
        deep_analyzer=AsyncMock(),
        report_generator=mock_report_gen,
        raw_post_repo=AsyncMock(),
        opportunity_repo=mock_opp_repo,
        report_repo=mock_report_repo,
        source_repo=AsyncMock(),
        preference_repo=AsyncMock(),
        deep_synthesizer=mock_deep_synthesizer,
        evidence_extractor=AsyncMock(),
        market_researcher=AsyncMock(),
        pipeline_run_repo=AsyncMock(),
    )

    result = await pipeline.run_for_public(shared)

    # Verify deep_synthesizer was called
    assert mock_deep_synthesizer.synthesize_all.called

    # Verify opportunities created with user_id=None
    assert mock_opp_repo.create_many.called
    opp_dicts = mock_opp_repo.create_many.call_args[0][0]
    assert opp_dicts[0]["user_id"] is None

    # Verify report created with user_id=None
    assert mock_report_repo.create.called
    report_kwargs = mock_report_repo.create.call_args[1]
    assert report_kwargs["user_id"] is None
    assert report_kwargs["trigger_type"] == "nightly"

    assert result["status"] == "success"


@pytest.mark.asyncio
async def test_nightly_pipeline_calls_run_for_public():
    """run_nightly_pipeline should call run_for_public after shared stages."""
    with (
        patch("app.services.pipeline_factory.create_pipeline") as mock_create,
        patch("app.services.pipeline_factory.async_session") as mock_session_ctx,
    ):
        mock_pipeline = AsyncMock()
        mock_shared = MagicMock()
        mock_shared.run_id = uuid.uuid4()
        mock_shared.clusters = [{"cluster_id": 0}]
        mock_shared.total_scanned = 100
        mock_pipeline.run_shared_stages.return_value = mock_shared
        mock_pipeline.run_for_public.return_value = {"status": "success"}
        mock_create.return_value = mock_pipeline

        # Mock DB session context manager
        mock_db = AsyncMock()
        mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_db)
        mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        # Mock UserRepo to return no eligible users
        with patch("app.services.pipeline_factory.UserRepo") as MockUserRepo:
            mock_user_repo = AsyncMock()
            mock_user_repo.list_eligible_for_nightly.return_value = []
            MockUserRepo.return_value = mock_user_repo

            from app.services.pipeline_factory import run_nightly_pipeline
            result = await run_nightly_pipeline()

        # Verify run_for_public was called with shared result
        mock_pipeline.run_for_public.assert_called_once_with(mock_shared)
