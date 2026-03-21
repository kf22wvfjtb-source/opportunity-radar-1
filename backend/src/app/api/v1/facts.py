import logging
import uuid

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_fact_repo, get_preference_repo
from app.auth import get_current_active_user, get_current_user_id
from app.config import DEFAULT_LANGUAGE
from app.repos.fact_repo import FactRepo
from app.repos.preference_repo import PreferenceRepo

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/facts", tags=["facts"])


class CreateFactRequest(BaseModel):
    facts: list[str]
    source: Literal["stated", "learned", "onboarding"] = "stated"


class FactResponse(BaseModel):
    id: str
    fact: str
    source: str
    category: str | None = None
    evidence_count: int
    contradict_count: int
    last_reinforced_at: str | None
    is_active: bool
    confidence_score: float
    priority: str


class UpdateFactRequest(BaseModel):
    fact: str | None = None
    category: str | None = None


async def _maybe_regenerate_narrative(
    user_id: uuid.UUID,
    language: str,
    fact_repo: FactRepo,
    preference_repo: PreferenceRepo,
) -> None:
    """Fire-and-forget narrative regeneration after fact mutations."""
    try:
        from app.llm import get_llm_provider
        from app.services.narrative_generator import NarrativeGenerator

        llm = get_llm_provider()
        gen = NarrativeGenerator(llm, fact_repo, preference_repo)
        summary = await gen.generate(user_id, language=language)
        if summary:
            await preference_repo.update_narrative(summary, user_id)
    except Exception as e:
        logger.warning(f"Background narrative regeneration failed (non-critical): {e}")


def _serialize_fact(f) -> dict:
    confidence_score = FactRepo.compute_confidence(f)
    return {
        "id": str(f.id),
        "fact": f.fact,
        "source": f.source,
        "category": f.category,
        "evidence_count": f.evidence_count,
        "contradict_count": f.contradict_count,
        "last_reinforced_at": f.last_reinforced_at.isoformat() if f.last_reinforced_at else None,
        "is_active": f.is_active,
        "confidence_score": round(confidence_score, 2),
        "priority": FactRepo.compute_priority(confidence_score),
    }


@router.get("")
async def list_facts(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: FactRepo = Depends(get_fact_repo),
):
    """Get all active facts for the current user."""
    facts = await repo.get_active_facts(user_id)
    return [_serialize_fact(f) for f in facts]


@router.post("")
async def create_facts(
    body: CreateFactRequest,
    user=Depends(get_current_active_user),
    repo: FactRepo = Depends(get_fact_repo),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
):
    """Create facts from onboarding or stated profile."""
    facts_data = [
        {"user_id": user.id, "fact": text.strip(), "source": body.source}
        for text in body.facts
        if text.strip()
    ]
    if not facts_data:
        return []
    created = await repo.create_many(facts_data)
    # Regenerate narrative (non-blocking on failure)
    await _maybe_regenerate_narrative(user.id, user.language or DEFAULT_LANGUAGE, repo, preference_repo)
    return [_serialize_fact(f) for f in created]


@router.delete("")
async def clear_all_facts(
    user=Depends(get_current_active_user),
    repo: FactRepo = Depends(get_fact_repo),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
):
    """Clear all active facts for the current user."""
    count = await repo.deactivate_all(user.id)
    # Clear narrative since all facts are gone
    await preference_repo.update_narrative("", user.id)
    return {"status": "cleared", "count": count}


@router.delete("/{fact_id}")
async def delete_fact(
    fact_id: uuid.UUID,
    user=Depends(get_current_active_user),
    repo: FactRepo = Depends(get_fact_repo),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
):
    """Soft-delete a fact (user-initiated)."""
    success = await repo.deactivate(fact_id, user.id)
    if not success:
        raise HTTPException(status_code=404, detail="Fact not found")
    await _maybe_regenerate_narrative(user.id, user.language or DEFAULT_LANGUAGE, repo, preference_repo)
    return {"status": "deleted"}


@router.patch("/{fact_id}")
async def update_fact(
    fact_id: uuid.UUID,
    body: UpdateFactRequest,
    user=Depends(get_current_active_user),
    repo: FactRepo = Depends(get_fact_repo),
    preference_repo: PreferenceRepo = Depends(get_preference_repo),
):
    """Update a fact's text or category."""
    kwargs = {}
    if body.fact is not None:
        kwargs["fact"] = body.fact
    if body.category is not None:
        if body.category not in ("interest", "goal", "background", "exclusion"):
            raise HTTPException(status_code=400, detail="Invalid category")
        kwargs["category"] = body.category
    if not kwargs:
        raise HTTPException(status_code=400, detail="Nothing to update")

    updated = await repo.update(fact_id, user.id, **kwargs)
    if not updated:
        raise HTTPException(status_code=404, detail="Fact not found")
    # Regenerate narrative if fact text changed
    if body.fact is not None:
        await _maybe_regenerate_narrative(user.id, user.language or DEFAULT_LANGUAGE, repo, preference_repo)
    return _serialize_fact(updated)
