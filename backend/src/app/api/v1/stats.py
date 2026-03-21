import uuid

from fastapi import APIRouter, Depends

from app.api.deps import get_opportunity_repo, get_feedback_repo, get_report_repo
from app.auth import get_current_user_id
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.feedback_repo import FeedbackRepo
from app.repos.report_repo import ReportRepo

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("")
async def get_stats(
    user_id: uuid.UUID = Depends(get_current_user_id),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
    feedback_repo: FeedbackRepo = Depends(get_feedback_repo),
    report_repo: ReportRepo = Depends(get_report_repo),
):
    total = await opportunity_repo.count(user_id=user_id)
    interested = await opportunity_repo.count(user_id=user_id, status="interested") + await opportunity_repo.count(user_id=user_id, status="starred")
    building = await opportunity_repo.count(user_id=user_id, status="building")
    dismissed = await opportunity_repo.count(user_id=user_id, status="dismissed") + await opportunity_repo.count(user_id=user_id, status="skipped")
    total_feedback = await feedback_repo.count_total(user_id=user_id)
    reports = await report_repo.list_reports(user_id=user_id, limit=1)

    platform_counts = await opportunity_repo.count_by_platform(user_id=user_id)

    return {
        "total_opportunities": total,
        "interested": interested,
        "building": building,
        "dismissed": dismissed,
        "total_feedback": total_feedback,
        "latest_report_date": str(reports[0].report_date) if reports else None,
        "by_platform": platform_counts,
    }


@router.get("/by-platform")
async def get_stats_by_platform(
    user_id: uuid.UUID = Depends(get_current_user_id),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    """Get opportunity counts broken down by platform."""
    return await opportunity_repo.count_by_platform(user_id=user_id)
