import uuid
from datetime import datetime, timezone
from dataclasses import asdict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_admin_user, get_current_user_id
from app.api.deps import get_pipeline_run_repo, get_raw_post_repo
from app.services.langfuse_service import RunCosts, StageCost

TEST_ADMIN_USER_ID = uuid.uuid4()
TEST_USER_ID = uuid.uuid4()


def _make_admin_user():
    user = MagicMock()
    user.id = TEST_ADMIN_USER_ID
    user.is_active = True
    user.is_admin = True
    return user


def _make_regular_user():
    user = MagicMock()
    user.id = TEST_USER_ID
    user.is_active = True
    user.is_admin = False
    return user


def _make_pipeline_run(**overrides):
    run = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "status": "completed",
        "failed_stage": None,
        "error_message": None,
        "started_at": datetime(2026, 3, 7, 10, 0, 0, tzinfo=timezone.utc),
        "collection_done_at": datetime(2026, 3, 7, 10, 1, 0, tzinfo=timezone.utc),
        "stage1_done_at": datetime(2026, 3, 7, 10, 2, 0, tzinfo=timezone.utc),
        "stage2_done_at": datetime(2026, 3, 7, 10, 3, 0, tzinfo=timezone.utc),
        "evidence_done_at": datetime(2026, 3, 7, 10, 4, 0, tzinfo=timezone.utc),
        "research_done_at": datetime(2026, 3, 7, 10, 5, 0, tzinfo=timezone.utc),
        "completed_at": datetime(2026, 3, 7, 10, 6, 0, tzinfo=timezone.utc),
        "posts_collected": 200,
        "posts_filtered": 50,
        "clusters_formed": 30,
        "source_breakdown": {"reddit": 100, "hn": 100},
        "stage2_clusters": [{"id": "c1", "label": "Test"}],
        "shared_evidence": {"c1": {"voices": []}},
        "shared_research": {"c1": {"competitors": []}},
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(run, k, v)
    return run


def _make_user_run(**overrides):
    ur = MagicMock()
    defaults = {
        "id": uuid.uuid4(),
        "run_id": uuid.uuid4(),
        "user_id": uuid.uuid4(),
        "status": "completed",
        "failed_stage": None,
        "error_message": None,
        "started_at": datetime(2026, 3, 7, 10, 3, 0, tzinfo=timezone.utc),
        "stage2_5_done_at": datetime(2026, 3, 7, 10, 3, 30, tzinfo=timezone.utc),
        "stage2_7_done_at": datetime(2026, 3, 7, 10, 4, 0, tzinfo=timezone.utc),
        "stage3_done_at": datetime(2026, 3, 7, 10, 5, 0, tzinfo=timezone.utc),
        "completed_at": datetime(2026, 3, 7, 10, 6, 0, tzinfo=timezone.utc),
        "opportunities_created": 5,
        "stage2_5_historical": {"matched": 3},
        "stage2_7_prematch": {"scores": [0.8, 0.6]},
    }
    defaults.update(overrides)
    for k, v in defaults.items():
        setattr(ur, k, v)
    return ur


@pytest.fixture
def mock_pipeline_run_repo():
    return AsyncMock()


@pytest.fixture
def mock_raw_post_repo():
    repo = AsyncMock()
    repo.session = AsyncMock()
    return repo


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def admin_client(mock_pipeline_run_repo, mock_raw_post_repo):
    """Create a test client with admin auth and pipeline repo overrides."""
    admin_user = _make_admin_user()
    app.dependency_overrides[get_current_admin_user] = lambda: admin_user
    app.dependency_overrides[get_pipeline_run_repo] = lambda: mock_pipeline_run_repo
    app.dependency_overrides[get_raw_post_repo] = lambda: mock_raw_post_repo

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
async def non_admin_client(mock_pipeline_run_repo, mock_raw_post_repo):
    """Create a test client with non-admin auth (should get 403)."""
    regular_user = _make_regular_user()

    # Override get_current_admin_user to raise 403 like the real implementation
    from fastapi import HTTPException

    def _deny():
        raise HTTPException(status_code=403, detail="Admin access required")

    app.dependency_overrides[get_current_admin_user] = _deny
    app.dependency_overrides[get_pipeline_run_repo] = lambda: mock_pipeline_run_repo
    app.dependency_overrides[get_raw_post_repo] = lambda: mock_raw_post_repo

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac

    app.dependency_overrides.clear()


# ── GET /admin/pipeline/runs ─────────────────────────────────────────


@pytest.mark.anyio
async def test_list_runs_success(admin_client, mock_pipeline_run_repo):
    run = _make_pipeline_run()
    mock_pipeline_run_repo.list_runs.return_value = [run]
    mock_pipeline_run_repo.count_runs.return_value = 1

    response = await admin_client.get("/api/v1/admin/pipeline/runs")
    assert response.status_code == 200
    data = response.json()
    assert "runs" in data
    assert "total" in data
    assert data["total"] == 1
    assert len(data["runs"]) == 1
    assert data["runs"][0]["id"] == str(run.id)
    assert data["runs"][0]["status"] == "completed"
    assert data["runs"][0]["posts_collected"] == 200


@pytest.mark.anyio
async def test_list_runs_forbidden_for_non_admin(non_admin_client):
    response = await non_admin_client.get("/api/v1/admin/pipeline/runs")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_runs_pagination(admin_client, mock_pipeline_run_repo):
    mock_pipeline_run_repo.list_runs.return_value = []
    mock_pipeline_run_repo.count_runs.return_value = 50

    response = await admin_client.get(
        "/api/v1/admin/pipeline/runs", params={"offset": 20, "limit": 10}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["offset"] == 20
    assert data["limit"] == 10
    assert data["total"] == 50
    mock_pipeline_run_repo.list_runs.assert_called_once_with(offset=20, limit=10)


# ── GET /admin/pipeline/runs/{run_id} ────────────────────────────────


@pytest.mark.anyio
async def test_get_run_detail_success(admin_client, mock_pipeline_run_repo, mock_raw_post_repo):
    run = _make_pipeline_run()
    mock_pipeline_run_repo.get_run.return_value = run

    # Mock the session.execute for stage1 stats queries
    mock_session = mock_raw_post_repo.session
    # Return 100 total, then 40 passed
    mock_session.execute.side_effect = [
        MagicMock(scalar=MagicMock(return_value=100)),
        MagicMock(scalar=MagicMock(return_value=40)),
    ]

    response = await admin_client.get(f"/api/v1/admin/pipeline/runs/{run.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(run.id)
    assert data["status"] == "completed"
    assert data["posts_collected"] == 200
    assert data["posts_filtered"] == 50
    assert data["clusters_formed"] == 30
    assert data["stage2_clusters"] == [{"id": "c1", "label": "Test"}]
    assert data["shared_evidence"] == {"c1": {"voices": []}}
    assert data["shared_research"] == {"c1": {"competitors": []}}
    assert data["stage1_stats"]["total_evaluated"] == 100
    assert data["stage1_stats"]["passed"] == 40
    assert data["stage1_stats"]["rejected"] == 60


@pytest.mark.anyio
async def test_get_run_detail_not_found(admin_client, mock_pipeline_run_repo):
    mock_pipeline_run_repo.get_run.return_value = None

    fake_id = uuid.uuid4()
    response = await admin_client.get(f"/api/v1/admin/pipeline/runs/{fake_id}")
    assert response.status_code == 404
    assert response.json()["detail"] == "Run not found"


# ── GET /admin/pipeline/runs/{run_id}/user-runs ──────────────────────


@pytest.mark.anyio
async def test_get_user_runs_success(admin_client, mock_pipeline_run_repo):
    run = _make_pipeline_run()
    mock_pipeline_run_repo.get_run.return_value = run

    ur = _make_user_run(run_id=run.id)
    mock_pipeline_run_repo.get_user_runs_for_run.return_value = [ur]

    response = await admin_client.get(f"/api/v1/admin/pipeline/runs/{run.id}/user-runs")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["id"] == str(ur.id)
    assert data[0]["run_id"] == str(ur.run_id)
    assert data[0]["user_id"] == str(ur.user_id)
    assert data[0]["status"] == "completed"
    assert data[0]["opportunities_created"] == 5


@pytest.mark.anyio
async def test_get_user_runs_not_found(admin_client, mock_pipeline_run_repo):
    mock_pipeline_run_repo.get_run.return_value = None

    fake_id = uuid.uuid4()
    response = await admin_client.get(f"/api/v1/admin/pipeline/runs/{fake_id}/user-runs")
    assert response.status_code == 404


# ── GET /admin/pipeline/runs/{run_id}/costs ──────────────────────────


@pytest.mark.anyio
async def test_get_run_costs_success(admin_client, mock_pipeline_run_repo):
    run = _make_pipeline_run()
    mock_pipeline_run_repo.get_run.return_value = run

    mock_costs = RunCosts(
        stages=[
            StageCost(
                stage="stage1_filter",
                prompt_tokens=5000,
                completion_tokens=1000,
                total_tokens=6000,
                cost_usd=0.012,
                model="deepseek-chat",
                call_count=10,
            ),
        ],
        total_tokens=6000,
        total_cost_usd=0.012,
    )

    with patch(
        "app.api.v1.admin_pipeline.langfuse_service"
    ) as mock_langfuse:
        mock_langfuse.get_run_costs.return_value = mock_costs

        response = await admin_client.get(
            f"/api/v1/admin/pipeline/runs/{run.id}/costs"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_tokens"] == 6000
        assert data["total_cost_usd"] == 0.012
        assert len(data["stages"]) == 1
        assert data["stages"][0]["stage"] == "stage1_filter"
        assert data["stages"][0]["call_count"] == 10

        mock_langfuse.get_run_costs.assert_called_once_with(str(run.id))


@pytest.mark.anyio
async def test_get_run_costs_not_found(admin_client, mock_pipeline_run_repo):
    mock_pipeline_run_repo.get_run.return_value = None

    fake_id = uuid.uuid4()
    response = await admin_client.get(f"/api/v1/admin/pipeline/runs/{fake_id}/costs")
    assert response.status_code == 404
