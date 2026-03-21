import uuid
from datetime import date, timedelta, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_opportunity_repo,
    get_report_repo,
    get_feedback_repo,
    get_note_repo,
    get_user_repo,
)
from app.api.serializers import serialize_opportunity
from app.auth import get_current_user_id
from app.models.database import get_db
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.report_repo import ReportRepo
from app.repos.feedback_repo import FeedbackRepo
from app.repos.note_repo import NoteRepo
from app.repos.user_repo import UserRepo

router = APIRouter(prefix="/me", tags=["personal-space"])


class NoteRequest(BaseModel):
    content: str


# --- My Opportunities ---

@router.get("/opportunities")
async def my_opportunities(
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    """List my opportunities, optionally filtered by status."""
    opps = await repo.list_opportunities(
        user_id=user_id,
        status=status,
        limit=limit,
        offset=offset,
    )
    return [serialize_opportunity(o) for o in opps]


# --- Notes ---

@router.get("/opportunities/{opportunity_id}/notes")
async def get_note(
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: NoteRepo = Depends(get_note_repo),
):
    note = await repo.get(user_id, opportunity_id)
    if not note:
        return {"content": "", "opportunity_id": str(opportunity_id)}
    return {
        "id": str(note.id),
        "opportunity_id": str(note.opportunity_id),
        "content": note.content,
        "updated_at": note.updated_at.isoformat() if note.updated_at else None,
    }


@router.put("/opportunities/{opportunity_id}/notes")
async def upsert_note(
    opportunity_id: uuid.UUID,
    body: NoteRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: NoteRepo = Depends(get_note_repo),
):
    note = await repo.upsert(user_id, opportunity_id, body.content)
    return {
        "id": str(note.id),
        "opportunity_id": str(note.opportunity_id),
        "content": note.content,
        "updated_at": note.updated_at.isoformat() if note.updated_at else None,
    }


# --- Stats ---

@router.get("/stats")
async def my_stats(
    user_id: uuid.UUID = Depends(get_current_user_id),
    opp_repo: OpportunityRepo = Depends(get_opportunity_repo),
    feedback_repo: FeedbackRepo = Depends(get_feedback_repo),
    report_repo: ReportRepo = Depends(get_report_repo),
    user_repo: UserRepo = Depends(get_user_repo),
):
    total = await opp_repo.count(user_id=user_id)
    interested = await opp_repo.count(user_id=user_id, status="interested") + await opp_repo.count(user_id=user_id, status="starred")
    building = await opp_repo.count(user_id=user_id, status="building")
    dismissed = await opp_repo.count(user_id=user_id, status="dismissed") + await opp_repo.count(user_id=user_id, status="skipped")
    feedback_count = await feedback_repo.count_total(user_id=user_id)
    report_count = await report_repo.count(user_id=user_id)
    top_categories = await opp_repo.count_by_category(user_id)

    user = await user_repo.get_by_id(user_id)
    member_since = user.created_at.isoformat() if user else None

    # Learning progress: ratio of feedback given vs threshold
    threshold = 20
    learning_progress = min(feedback_count / threshold, 1.0) if threshold > 0 else 0

    return {
        "total_reports": report_count,
        "total_opportunities_seen": total,
        "interested_count": interested,
        "building_count": building,
        "dismissed_count": dismissed,
        "feedback_given": feedback_count,
        "learning_progress": round(learning_progress, 2),
        "top_categories": top_categories,
        "member_since": member_since,
    }


# --- Reports ---

@router.get("/reports")
async def my_reports(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    report_repo: ReportRepo = Depends(get_report_repo),
):
    reports = await report_repo.list_reports(user_id=user_id, limit=limit, offset=offset)
    return [
        {
            "id": str(r.id),
            "report_date": str(r.report_date),
            "briefing": (
                (r.briefing or "")[:200] + "..."
                if r.briefing and len(r.briefing) > 200
                else r.briefing
            ),
            "stats": r.stats,
        }
        for r in reports
    ]


@router.get("/reports/{report_date}")
async def my_report_by_date(
    report_date: date,
    user_id: uuid.UUID = Depends(get_current_user_id),
    report_repo: ReportRepo = Depends(get_report_repo),
    opp_repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    report = await report_repo.get_by_date(report_date, user_id=user_id)
    if not report:
        raise HTTPException(status_code=404, detail=f"No report for {report_date}")

    # Hydrate report
    result = {
        "id": str(report.id),
        "report_date": str(report.report_date),
        "briefing": report.briefing,
        "stats": report.stats,
        "high_priority": [],
        "notable": [],
        "low_priority": [],
    }
    for tier_key, id_list in [
        ("high_priority", report.high_priority_ids or []),
        ("notable", report.notable_ids or []),
        ("low_priority", report.low_priority_ids or []),
    ]:
        if id_list:
            opps = await opp_repo.get_by_ids(
                [uuid.UUID(id_str) for id_str in id_list if id_str],
                user_id=user_id,
            )
            result[tier_key] = [serialize_opportunity(o) for o in opps]
    return result


# --- Trends ---

@router.get("/trends/weekly")
async def weekly_trends(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    opps = await repo.list_opportunities(
        user_id=user_id,
        sort_by="created_at",
        sort_desc=True,
        limit=100,
    )
    # Filter to last 7 days
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)
    weekly = [o for o in opps if o.created_at and o.created_at >= week_ago]

    by_category: dict[str, int] = {}
    for o in weekly:
        cat = o.category or "uncategorized"
        by_category[cat] = by_category.get(cat, 0) + 1

    return {
        "period": "weekly",
        "total": len(weekly),
        "by_category": by_category,
    }


@router.get("/trends/monthly")
async def monthly_trends(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    opps = await repo.list_opportunities(
        user_id=user_id,
        sort_by="created_at",
        sort_desc=True,
        limit=500,
    )
    month_ago = datetime.now(timezone.utc) - timedelta(days=30)
    monthly = [o for o in opps if o.created_at and o.created_at >= month_ago]

    by_category: dict[str, int] = {}
    for o in monthly:
        cat = o.category or "uncategorized"
        by_category[cat] = by_category.get(cat, 0) + 1

    return {
        "period": "monthly",
        "total": len(monthly),
        "by_category": by_category,
    }


@router.get("/trends/categories")
async def category_trends(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    return await repo.count_by_category(user_id)
