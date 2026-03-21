import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_report_repo, get_opportunity_repo
from app.api.serializers import serialize_opportunity
from app.auth import get_current_user_id
from app.config import beijing_today
from app.repos.report_repo import ReportRepo
from app.repos.opportunity_repo import OpportunityRepo

router = APIRouter(prefix="/reports", tags=["reports"])


async def _hydrate_report(
    report,
    opportunity_repo: OpportunityRepo,
    user_id: uuid.UUID | None = None,
) -> dict:
    """Hydrate a DailyReport ORM object with full opportunity details."""
    result = {
        "id": str(report.id),
        "report_date": str(report.report_date),
        "briefing": report.briefing,
        "stats": report.stats,
        "source_breakdown": report.source_breakdown,
        "funnel_stats": report.funnel_stats,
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
            opps = await opportunity_repo.get_by_ids(
                [uuid.UUID(id_str) for id_str in id_list if id_str],
                user_id=user_id,
            )
            result[tier_key] = [serialize_opportunity(o) for o in opps]

    return result


@router.get("/today")
async def get_today_report(
    user_id: uuid.UUID = Depends(get_current_user_id),
    report_repo: ReportRepo = Depends(get_report_repo),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    report = await report_repo.get_by_date(beijing_today(), user_id=user_id)
    if report:
        result = await _hydrate_report(report, opportunity_repo, user_id=user_id)
        result["is_today"] = True
        return result

    # Fallback: return the most recent report
    reports = await report_repo.list_reports(user_id=user_id, limit=1)
    if reports:
        result = await _hydrate_report(reports[0], opportunity_repo, user_id=user_id)
        result["is_today"] = False
        result["fallback_reason"] = "no_report_today"
        return result

    raise HTTPException(status_code=404, detail="No reports available")


@router.get("/{report_date}")
async def get_report_by_date(
    report_date: date,
    user_id: uuid.UUID = Depends(get_current_user_id),
    report_repo: ReportRepo = Depends(get_report_repo),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    report = await report_repo.get_by_date(report_date, user_id=user_id)
    if not report:
        raise HTTPException(status_code=404, detail=f"No report for {report_date}")
    return await _hydrate_report(report, opportunity_repo, user_id=user_id)


@router.get("")
async def list_reports(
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
