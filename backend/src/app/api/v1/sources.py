import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_source_repo
from app.auth import get_current_user_id
from app.repos.source_repo import SourceRepo

router = APIRouter(prefix="/sources", tags=["sources"])


class CreateSourceRequest(BaseModel):
    platform: str = "reddit"
    name: str  # e.g. "r/SaaS"
    identifier: str  # e.g. "SaaS"
    tier: int = 1
    config: dict | None = None


class UpdateSourceRequest(BaseModel):
    is_active: bool | None = None
    name: str | None = None


@router.get("")
async def list_sources(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: SourceRepo = Depends(get_source_repo),
):
    sources = await repo.list_all(user_id=user_id)
    return [
        {
            "id": str(s.id),
            "platform": s.platform,
            "name": s.name,
            "identifier": s.identifier,
            "tier": s.tier,
            "is_active": s.is_active,
            "config": s.config,
        }
        for s in sources
    ]


@router.post("", status_code=201)
async def create_source(
    body: CreateSourceRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: SourceRepo = Depends(get_source_repo),
):
    source = await repo.create(
        user_id=user_id,
        platform=body.platform,
        name=body.name,
        identifier=body.identifier,
        tier=body.tier,
        config=body.config,
    )
    return {"id": str(source.id), "name": source.name, "identifier": source.identifier}


@router.get("/platforms")
async def list_platforms(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: SourceRepo = Depends(get_source_repo),
):
    """Get list of unique platforms that have active sources for this user."""
    sources = await repo.list_active(user_id=user_id)
    platforms = sorted(set(s.platform for s in sources))
    return platforms


@router.patch("/{source_id}")
async def update_source(
    source_id: uuid.UUID,
    body: UpdateSourceRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: SourceRepo = Depends(get_source_repo),
):
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    source = await repo.update(source_id, user_id, **updates)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")
    return {
        "id": str(source.id),
        "platform": source.platform,
        "name": source.name,
        "identifier": source.identifier,
        "tier": source.tier,
        "is_active": source.is_active,
        "config": source.config,
    }


@router.delete("/{source_id}")
async def delete_source(
    source_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: SourceRepo = Depends(get_source_repo),
):
    deleted = await repo.delete(source_id, user_id=user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Source not found")
    return {"status": "deleted"}
