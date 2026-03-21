import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_opportunity_repo
from app.api.serializers import serialize_opportunity
from app.auth import get_current_user_id
from app.repos.opportunity_repo import OpportunityRepo

router = APIRouter(prefix="/trends", tags=["trends"])


@router.get("")
async def list_trends(
    days: int = Query(default=7, ge=1, le=90),
    direction: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    """Get trending opportunities, optionally filtered by trend direction."""
    opps = await repo.list_trending(
        user_id=user_id, days=days, direction=direction, limit=limit
    )
    return [serialize_opportunity(o) for o in opps]
