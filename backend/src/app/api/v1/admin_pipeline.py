import uuid
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func

from app.api.deps import get_pipeline_run_repo, get_raw_post_repo
from app.auth import get_current_admin_user
from app.models.raw_post import RawPost
from app.repos.pipeline_run_repo import PipelineRunRepo
from app.repos.raw_post_repo import RawPostRepo
from app.services.langfuse_service import LangfuseService

router = APIRouter(prefix="/admin/pipeline", tags=["admin"])

langfuse_service = LangfuseService()


@router.get("/runs")
async def list_runs(
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    _admin=Depends(get_current_admin_user),
    repo: PipelineRunRepo = Depends(get_pipeline_run_repo),
):
    runs = await repo.list_runs(offset=offset, limit=limit)
    total = await repo.count_runs()
    return {
        "runs": [
            {
                "id": str(r.id),
                "status": r.status,
                "failed_stage": r.failed_stage,
                "error_message": r.error_message[:200] if r.error_message else None,
                "started_at": r.started_at.isoformat() if r.started_at else None,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "posts_collected": r.posts_collected,
                "posts_filtered": r.posts_filtered,
                "clusters_formed": r.clusters_formed,
                "source_breakdown": r.source_breakdown,
            }
            for r in runs
        ],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.get("/runs/{run_id}")
async def get_run_detail(
    run_id: uuid.UUID,
    _admin=Depends(get_current_admin_user),
    repo: PipelineRunRepo = Depends(get_pipeline_run_repo),
    raw_post_repo: RawPostRepo = Depends(get_raw_post_repo),
):
    run = await repo.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    session = raw_post_repo.session
    s1_total = (await session.execute(
        select(func.count()).select_from(RawPost).where(RawPost.stage1_run_id == run_id)
    )).scalar() or 0
    s1_passed = (await session.execute(
        select(func.count()).select_from(RawPost).where(
            RawPost.stage1_run_id == run_id, RawPost.stage1_passed == True
        )
    )).scalar() or 0

    return {
        "id": str(run.id),
        "status": run.status,
        "failed_stage": run.failed_stage,
        "error_message": run.error_message,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "collection_done_at": run.collection_done_at.isoformat() if run.collection_done_at else None,
        "stage1_done_at": run.stage1_done_at.isoformat() if run.stage1_done_at else None,
        "stage2_done_at": run.stage2_done_at.isoformat() if run.stage2_done_at else None,
        "evidence_done_at": run.evidence_done_at.isoformat() if run.evidence_done_at else None,
        "research_done_at": run.research_done_at.isoformat() if run.research_done_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "posts_collected": run.posts_collected,
        "posts_filtered": run.posts_filtered,
        "clusters_formed": run.clusters_formed,
        "source_breakdown": run.source_breakdown,
        "stage2_clusters": run.stage2_clusters,
        "shared_evidence": run.shared_evidence,
        "shared_research": run.shared_research,
        "stage1_stats": {
            "total_evaluated": s1_total,
            "passed": s1_passed,
            "rejected": s1_total - s1_passed,
        },
    }


@router.get("/runs/{run_id}/user-runs")
async def get_user_runs(
    run_id: uuid.UUID,
    _admin=Depends(get_current_admin_user),
    repo: PipelineRunRepo = Depends(get_pipeline_run_repo),
):
    run = await repo.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    user_runs = await repo.get_user_runs_for_run(run_id)
    return [
        {
            "id": str(ur.id),
            "run_id": str(ur.run_id),
            "user_id": str(ur.user_id),
            "status": ur.status,
            "failed_stage": ur.failed_stage,
            "error_message": ur.error_message,
            "started_at": ur.started_at.isoformat() if ur.started_at else None,
            "stage2_5_done_at": ur.stage2_5_done_at.isoformat() if ur.stage2_5_done_at else None,
            "stage2_7_done_at": ur.stage2_7_done_at.isoformat() if ur.stage2_7_done_at else None,
            "stage3_done_at": ur.stage3_done_at.isoformat() if ur.stage3_done_at else None,
            "completed_at": ur.completed_at.isoformat() if ur.completed_at else None,
            "opportunities_created": ur.opportunities_created,
            "stage2_5_historical": ur.stage2_5_historical,
            "stage2_7_prematch": ur.stage2_7_prematch,
        }
        for ur in user_runs
    ]


@router.get("/runs/{run_id}/stage1-posts")
async def get_stage1_posts(
    run_id: uuid.UUID,
    passed: bool | None = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    _admin=Depends(get_current_admin_user),
    raw_post_repo: RawPostRepo = Depends(get_raw_post_repo),
):
    """Get posts evaluated in stage1 for this run."""
    posts = await raw_post_repo.get_stage1_results(run_id, passed=passed, offset=offset, limit=limit)
    return [
        {
            "source_id": p.source_id,
            "source": p.source,
            "title": p.title,
            "url": p.url,
            "score": p.score,
            "stage1_passed": p.stage1_passed,
            "stage1_score": p.stage1_score,
            "stage1_pain_type": p.stage1_pain_type,
        }
        for p in posts
    ]


@router.get("/runs/{run_id}/costs")
async def get_run_costs(
    run_id: uuid.UUID,
    _admin=Depends(get_current_admin_user),
    repo: PipelineRunRepo = Depends(get_pipeline_run_repo),
):
    run = await repo.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    costs = langfuse_service.get_run_costs(str(run_id))
    return asdict(costs)
