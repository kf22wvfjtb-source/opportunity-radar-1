import json
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import get_preference_repo, get_feedback_repo, get_fact_repo, get_opportunity_repo
from app.auth import get_current_user_id, get_current_active_user
from app.repos.preference_repo import PreferenceRepo
from app.repos.feedback_repo import FeedbackRepo
from app.repos.fact_repo import FactRepo
from app.repos.opportunity_repo import OpportunityRepo

router = APIRouter(prefix="/preferences", tags=["preferences"])


class UpdateStatedProfileRequest(BaseModel):
    profile: str


class UpdateSummaryRequest(BaseModel):
    summary: str


@router.get("")
async def get_preferences(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: PreferenceRepo = Depends(get_preference_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    pref = await repo.get_current(user_id=user_id)
    facts = await fact_repo.get_active_facts(user_id)
    if not pref:
        return {
            "user_stated_profile": None,
            "learned_profile": None,
            "merged_profile": None,
            "category_weights": None,
            "keyword_affinities": None,
            "anti_patterns": None,
            "narrative_summary": None,
            "narrative_generated_at": None,
            "version": 0,
            "sample_size": 0,
            "fact_count": len(facts),
        }
    return {
        "user_stated_profile": pref.user_stated_profile,
        "learned_profile": pref.learned_profile,
        "merged_profile": pref.merged_profile,
        "category_weights": pref.category_weights,
        "keyword_affinities": pref.keyword_affinities,
        "anti_patterns": pref.anti_patterns,
        "narrative_summary": pref.narrative_summary,
        "narrative_generated_at": pref.narrative_generated_at.isoformat() if pref.narrative_generated_at else None,
        "version": pref.version,
        "sample_size": pref.sample_size,
        "fact_count": len(facts),
    }


@router.put("/stated")
async def update_stated_profile(
    body: UpdateStatedProfileRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: PreferenceRepo = Depends(get_preference_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    pref = await repo.update_stated_profile(body.profile, user_id=user_id)
    # Upsert stated fact: update existing source="stated" fact or create new
    if body.profile.strip():
        from sqlalchemy import select
        from app.models.user_fact import UserFact
        stmt = select(UserFact).where(
            UserFact.user_id == user_id,
            UserFact.source == "stated",
            UserFact.is_active.is_(True),
        ).limit(1)
        result = await fact_repo.session.execute(stmt)
        existing_fact = result.scalar_one_or_none()
        if existing_fact:
            existing_fact.fact = body.profile.strip()
            await fact_repo.session.commit()
        else:
            await fact_repo.create(
                user_id=user_id,
                fact=body.profile.strip(),
                source="stated",
            )
    return {"version": pref.version, "user_stated_profile": pref.user_stated_profile}


@router.get("/learning-status")
async def get_learning_status(
    user_id: uuid.UUID = Depends(get_current_user_id),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
    feedback_repo: FeedbackRepo = Depends(get_feedback_repo),
):
    pref = await preference_repo.get_current(user_id=user_id)
    total_feedback = await feedback_repo.count_total(user_id=user_id)
    return {
        "total_feedback": total_feedback,
        "threshold": 20,
        "learning_active": total_feedback >= 20,
        "current_version": pref.version if pref else 0,
        "sample_size": pref.sample_size if pref else 0,
    }


# --- Narrative summary endpoints ---


@router.get("/summary")
async def get_summary(
    user_id: uuid.UUID = Depends(get_current_user_id),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    """Get the current narrative summary for the user."""
    profile = await preference_repo.get_current(user_id)
    fact_count = await fact_repo.count_active(user_id)
    return {
        "summary": profile.narrative_summary if profile else None,
        "generated_at": profile.narrative_generated_at.isoformat() if profile and profile.narrative_generated_at else None,
        "fact_count": fact_count,
        "version": profile.version if profile else 0,
    }


@router.put("/summary")
async def update_summary(
    body: UpdateSummaryRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
):
    """User edits the narrative summary text."""
    profile = await preference_repo.update_narrative(body.summary, user_id)
    return {
        "summary": profile.narrative_summary,
        "generated_at": profile.narrative_generated_at.isoformat() if profile.narrative_generated_at else None,
    }


@router.post("/summary/generate")
async def generate_summary(
    user=Depends(get_current_active_user),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    """Trigger LLM generation of the narrative summary from active facts."""
    from app.llm import get_llm_provider
    from app.services.narrative_generator import NarrativeGenerator

    llm = get_llm_provider()
    generator = NarrativeGenerator(llm, fact_repo, preference_repo)
    from app.config import DEFAULT_LANGUAGE
    summary = await generator.generate(user.id, language=user.language or DEFAULT_LANGUAGE)
    if not summary:
        raise HTTPException(status_code=422, detail="No active facts to generate summary from")
    profile = await preference_repo.update_narrative(summary, user.id)
    return {
        "summary": profile.narrative_summary,
        "generated_at": profile.narrative_generated_at.isoformat() if profile.narrative_generated_at else None,
    }


@router.post("/summary/generate/stream")
async def generate_summary_stream(
    user=Depends(get_current_active_user),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    """Stream narrative summary generation token-by-token via SSE."""
    from app.llm import get_llm_provider
    from app.services.narrative_generator import NarrativeGenerator

    llm = get_llm_provider()
    generator = NarrativeGenerator(llm, fact_repo, preference_repo)

    # Pre-check facts exist before starting stream
    facts = await fact_repo.get_active_facts(user.id)
    if not facts:
        raise HTTPException(status_code=422, detail="No active facts to generate summary from")

    async def event_stream():
        full_text = ""
        try:
            from app.config import DEFAULT_LANGUAGE
            async for chunk in generator.generate_stream(user.id, language=user.language or DEFAULT_LANGUAGE):
                full_text += chunk
                yield f"data: {json.dumps({'token': chunk})}\n\n"

            # Save completed summary to DB
            full_text = full_text.strip()
            profile = await preference_repo.update_narrative(full_text, user.id)
            yield f"event: done\ndata: {json.dumps({'summary': full_text, 'generated_at': profile.narrative_generated_at.isoformat() if profile.narrative_generated_at else None})}\n\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'message': str(e)})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# --- Personalization impact endpoint ---


@router.get("/impact")
async def get_impact(
    user_id: uuid.UUID = Depends(get_current_user_id),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    """Show how user facts affected recent opportunity scoring."""
    opportunities = await opportunity_repo.list_opportunities(
        user_id=user_id,
        sort_by="analyzed_at",
        sort_desc=True,
        limit=20,
    )

    facts = await fact_repo.get_active_facts(user_id)
    fact_map = {str(f.id): f.fact for f in facts}

    impacts = []
    for opp in opportunities:
        if not opp.matched_fact_ids or not opp.preference_match_score:
            continue

        impact_type = "boost" if opp.preference_match_score >= 6.0 else "suppress"
        matched_texts = [
            fact_map.get(fid, fid) for fid in (opp.matched_fact_ids or [])
        ]

        impacts.append({
            "type": impact_type,
            "opportunity_title": opp.title,
            "matched_facts": matched_texts,
            "matched_fact_ids": opp.matched_fact_ids,
            "preference_score": opp.preference_match_score,
            "overall_score": opp.overall_score,
            "report_date": opp.analyzed_at.isoformat() if opp.analyzed_at else None,
        })

    boosts = [i for i in impacts if i["type"] == "boost"][:3]
    suppressions = [i for i in impacts if i["type"] == "suppress"][:2]
    return {"impacts": boosts + suppressions}
