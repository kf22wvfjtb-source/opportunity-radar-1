import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel

from app.api.deps import (
    get_embedding_provider,
    get_interaction_repo,
    get_opportunity_embedding_repo,
    get_opportunity_repo,
    get_opportunity_snapshot_repo,
    get_raw_post_repo,
    get_feedback_repo,
    get_opportunity_link_repo,
)
from app.api.serializers import serialize_opportunity
from app.auth import get_current_user_id
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo
from app.repos.raw_post_repo import RawPostRepo
from app.repos.feedback_repo import FeedbackRepo
from app.repos.interaction_repo import InteractionRepo
from app.repos.opportunity_link_repo import OpportunityLinkRepo

router = APIRouter(prefix="/opportunities", tags=["opportunities"])


class UpdateStatusRequest(BaseModel):
    status: str  # "new", "starred", "skipped", "building" (legacy: "interested", "dismissed")
    reason: str | None = None  # Optional reason for feedback


async def _extract_facts_from_feedback(
    user_id: uuid.UUID,
    opportunity: dict,
    action: str,
    reason: str | None,
):
    """Background task: extract preference facts from feedback."""
    from app.llm import get_llm_provider
    from app.models.database import async_session
    from app.services.fact_extractor import FactExtractor
    from app.repos.fact_repo import FactRepo
    from app.repos.user_repo import UserRepo

    try:
        async with async_session() as session:
            user = await UserRepo(session).get_by_id(user_id)
            from app.config import DEFAULT_LANGUAGE
            language = user.language if user and user.language else DEFAULT_LANGUAGE
            fact_repo = FactRepo(session)
            llm = get_llm_provider()
            extractor = FactExtractor(llm=llm, fact_repo=fact_repo)
            await extractor.extract_from_feedback(
                user_id=user_id,
                opportunity=opportunity,
                action=action,
                reason=reason,
                language=language,
            )
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Background fact extraction failed: {e}")


@router.get("")
async def list_opportunities(
    category: str | None = None,
    status: str | None = None,
    min_score: float | None = None,
    pain_type: str | None = None,
    platform: str | None = None,
    trend_direction: str | None = None,
    sort_by: str = "overall_score",
    sort_desc: bool = True,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    opps = await repo.list_opportunities(
        user_id=user_id,
        category=category,
        status=status,
        min_score=min_score,
        pain_type=pain_type,
        platform=platform,
        trend_direction=trend_direction,
        sort_by=sort_by,
        sort_desc=sort_desc,
        limit=limit,
        offset=offset,
    )
    return [serialize_opportunity(o) for o in opps]


@router.get("/starred")
async def list_starred_opportunities(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
    snapshot_repo: OpportunitySnapshotRepo = Depends(get_opportunity_snapshot_repo),
):
    """List all starred opportunities with recent snapshots for tracking radar."""
    opportunities = await repo.list_starred(user_id, limit, offset)
    results = [serialize_opportunity(o) for o in opportunities]

    # Attach recent snapshots for trend sparklines
    opp_ids = [o.id for o in opportunities]
    snapshots_map = await snapshot_repo.list_recent_for_opportunities(opp_ids)
    for opp_dict in results:
        opp_id = uuid.UUID(opp_dict["id"])
        snaps = snapshots_map.get(opp_id, [])
        opp_dict["recent_snapshots"] = [
            {
                "date": str(s.snapshot_date),
                "score": s.overall_score,
                "post_count": s.post_count,
                "upvotes": s.total_upvotes,
                "comments": s.total_comments,
                "platforms": s.platform_count,
            }
            for s in snaps
        ]

    return results


@router.get("/search")
async def search_opportunities(
    q: str = "",
    category: str | None = None,
    status: str | None = None,
    min_score: float | None = None,
    sort_by: str = "relevance",
    sort_desc: bool = True,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
    embedding_repo: "OpportunityEmbeddingRepo" = Depends(get_opportunity_embedding_repo),
    embedding_provider: "EmbeddingProvider" = Depends(get_embedding_provider),
):
    """Search opportunities with semantic search or browse all."""
    if not q.strip():
        effective_sort = "overall_score" if sort_by == "relevance" else sort_by
        opps = await repo.list_opportunities(
            user_id=user_id,
            category=category,
            status=status,
            min_score=min_score,
            sort_by=effective_sort,
            sort_desc=sort_desc,
            limit=limit,
            offset=offset,
        )
        total = await repo.count(user_id=user_id, status=status)
        return {
            "items": [serialize_opportunity(o) for o in opps],
            "total": total,
            "has_more": offset + limit < total,
        }

    # Semantic search
    query_vec = await embedding_provider.embed([q.strip()])
    query_embedding = query_vec[0].tolist()

    results = await embedding_repo.search_similar(
        query_embedding=query_embedding,
        user_id=user_id,
        limit=limit + offset,
        category=category,
        status=status,
        min_score=min_score,
    )

    # Recommendations when few results
    recommendations = []
    if len(results) < 5:
        wider = await embedding_repo.search_similar(
            query_embedding=query_embedding,
            user_id=user_id,
            limit=20,
        )
        existing_ids = {r[0] for r in results}
        recommendations = [(oid, dist) for oid, dist in wider if oid not in existing_ids]

    # Fetch full objects
    result_ids = [r[0] for r in results]
    rec_ids = [r[0] for r in recommendations]
    all_ids = result_ids + rec_ids

    if not all_ids:
        return {"items": [], "total": 0, "has_more": False}

    opps = await repo.get_by_ids(all_ids, user_id=user_id)
    opp_map = {o.id: o for o in opps}

    items = []
    for opp_id, distance in results[offset:offset + limit]:
        opp = opp_map.get(opp_id)
        if opp:
            data = serialize_opportunity(opp)
            data["similarity_score"] = round(1 - distance / 2, 4)
            items.append(data)

    for opp_id, distance in recommendations[:10]:
        opp = opp_map.get(opp_id)
        if opp:
            data = serialize_opportunity(opp)
            data["similarity_score"] = round(1 - distance / 2, 4)
            data["is_recommendation"] = True
            items.append(data)

    return {
        "items": items,
        "total": len(results),
        "has_more": offset + limit < len(results),
    }


@router.get("/categories")
async def list_categories(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    """Return distinct categories for the current user's opportunities."""
    counts = await repo.count_by_category(user_id)
    return sorted(counts.keys())


@router.get("/{opportunity_id}/trend")
async def get_opportunity_trend(
    opportunity_id: uuid.UUID,
    days: int = Query(default=30, ge=1, le=365),
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
    snapshot_repo: OpportunitySnapshotRepo = Depends(get_opportunity_snapshot_repo),
):
    """Get trend snapshots for a specific opportunity."""
    opp = await repo.get_by_id_for_user(opportunity_id, user_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    snapshots = await snapshot_repo.list_by_opportunity(opportunity_id, days=days)
    return [
        {
            "date": str(s.snapshot_date),
            "score": s.overall_score,
            "post_count": s.post_count,
            "upvotes": s.total_upvotes,
            "comments": s.total_comments,
            "platforms": s.platform_count,
        }
        for s in snapshots
    ]


@router.get("/{opportunity_id}/source-posts")
async def get_opportunity_source_posts(
    opportunity_id: uuid.UUID,
    limit: int = Query(default=10, ge=1, le=50),
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
    raw_post_repo: RawPostRepo = Depends(get_raw_post_repo),
):
    """Get the raw source posts that contributed to this opportunity."""
    opp = await repo.get_by_id_for_user(opportunity_id, user_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    source_ids = opp.source_posts or []
    if not source_ids:
        return []

    posts = await raw_post_repo.get_by_source_ids(source_ids, limit=limit)
    return [
        {
            "source_id": p.source_id,
            "title": p.title,
            "url": p.url,
            "source": p.source,
            "community": p.community,
            "score": p.score,
            "num_comments": p.num_comments,
            "posted_at": p.posted_at.isoformat() if p.posted_at else None,
        }
        for p in posts
    ]


@router.get("/{opportunity_id}/delta")
async def get_opportunity_delta(
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
    snapshot_repo: OpportunitySnapshotRepo = Depends(get_opportunity_snapshot_repo),
    interaction_repo: InteractionRepo = Depends(get_interaction_repo),
):
    """Get changes since the user's last view of this opportunity."""
    opp = await repo.get_by_id_for_user(opportunity_id, user_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    last_viewed_at = await interaction_repo.get_last_view(user_id, opportunity_id)

    if not last_viewed_at:
        return {
            "new_posts": None,
            "heat_change_pct": None,
            "new_platforms": None,
            "score_change": None,
            "last_viewed_at": None,
        }

    # Get snapshots (returned in date-ascending order)
    snapshots = await snapshot_repo.list_by_opportunity(opportunity_id, days=90)
    if len(snapshots) < 2:
        return {
            "new_posts": None,
            "heat_change_pct": None,
            "new_platforms": None,
            "score_change": None,
            "last_viewed_at": last_viewed_at.isoformat(),
        }

    latest = snapshots[-1]
    # Find closest snapshot before or on the view date
    view_date = last_viewed_at.date()
    baseline = snapshots[0]
    for s in snapshots:
        if s.snapshot_date <= view_date:
            baseline = s
        else:
            break

    new_posts = max((latest.post_count or 0) - (baseline.post_count or 0), 0)
    old_heat = (baseline.total_upvotes or 0) + (baseline.total_comments or 0)
    new_heat = (latest.total_upvotes or 0) + (latest.total_comments or 0)
    heat_change_pct = round(((new_heat - old_heat) / old_heat * 100) if old_heat > 0 else 0, 1)
    score_change = round((latest.overall_score or 0) - (baseline.overall_score or 0), 1)

    new_platform_count = (latest.platform_count or 0) - (baseline.platform_count or 0)
    new_platforms = []
    if new_platform_count > 0:
        new_platforms = [f"+{new_platform_count} platforms"]

    return {
        "new_posts": new_posts,
        "heat_change_pct": heat_change_pct,
        "new_platforms": new_platforms if new_platforms else None,
        "score_change": score_change,
        "last_viewed_at": last_viewed_at.isoformat(),
    }


@router.get("/{opportunity_id}")
async def get_opportunity(
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    opp = await repo.get_by_id_for_user(opportunity_id, user_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    return serialize_opportunity(opp)


@router.get("/{opportunity_id}/related")
async def get_related_opportunities(
    opportunity_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    link_repo: OpportunityLinkRepo = Depends(get_opportunity_link_repo),
    opp_repo: OpportunityRepo = Depends(get_opportunity_repo),
):
    """Get opportunities related to this one via OpportunityLink."""
    # Verify the opportunity belongs to the user
    opp = await opp_repo.get_by_id_for_user(opportunity_id, user_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")

    links = await link_repo.get_related(opportunity_id)
    if not links:
        return []

    related_ids = set()
    for link in links:
        if link.opportunity_id_a != opportunity_id:
            related_ids.add(link.opportunity_id_a)
        if link.opportunity_id_b != opportunity_id:
            related_ids.add(link.opportunity_id_b)

    related_opps = await opp_repo.get_by_ids(list(related_ids), user_id=user_id)
    opp_map = {o.id: o for o in related_opps}

    results = []
    for link in links:
        other_id = (
            link.opportunity_id_b
            if link.opportunity_id_a == opportunity_id
            else link.opportunity_id_a
        )
        opp = opp_map.get(other_id)
        if opp:
            results.append({
                "link_type": link.link_type,
                "similarity_score": link.similarity_score,
                "opportunity": serialize_opportunity(opp),
            })
    return results


@router.patch("/{opportunity_id}")
async def update_opportunity_status(
    opportunity_id: uuid.UUID,
    body: UpdateStatusRequest,
    background_tasks: BackgroundTasks,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: OpportunityRepo = Depends(get_opportunity_repo),
    feedback_repo: FeedbackRepo = Depends(get_feedback_repo),
):
    opp = await repo.update_status(opportunity_id, body.status, user_id=user_id)
    if not opp:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    if body.status in ("interested", "dismissed", "starred", "skipped"):
        await feedback_repo.create(
            opportunity_id=opportunity_id,
            action=body.status,
            reason=body.reason,
            user_id=user_id,
        )
        # Trigger async fact extraction (non-blocking)
        background_tasks.add_task(
            _extract_facts_from_feedback,
            user_id=user_id,
            opportunity=serialize_opportunity(opp),
            action=body.status,
            reason=body.reason,
        )
    return serialize_opportunity(opp)
