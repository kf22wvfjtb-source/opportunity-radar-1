import time
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_source_repo
from app.auth import get_current_admin_user
from app.repos.source_repo import SourceRepo
from app.services.pipeline_factory import create_collectors

router = APIRouter(prefix="/admin/sources", tags=["admin"])


@router.get("")
async def list_all_sources(
    _admin=Depends(get_current_admin_user),
    repo: SourceRepo = Depends(get_source_repo),
):
    """List all sources grouped by platform with last-run stats."""
    sources = await repo.list_all()

    platforms: dict[str, list[dict]] = {}
    for s in sources:
        entry = {
            "id": str(s.id),
            "name": s.name,
            "identifier": s.identifier,
            "tier": s.tier,
            "is_active": s.is_active,
            "config": s.config or {},
            "last_run": {
                "at": s.last_run_at.isoformat() if s.last_run_at else None,
                "post_count": s.last_run_post_count,
                "duration_ms": s.last_run_duration_ms,
                "status": s.last_run_status,
                "error": s.last_run_error,
            },
        }
        platforms.setdefault(s.platform, []).append(entry)

    return {
        "platforms": [
            {"platform": p, "sources": srcs}
            for p, srcs in sorted(platforms.items())
        ]
    }


class UpdateSourceRequest(BaseModel):
    name: str | None = None
    identifier: str | None = None
    tier: int | None = None
    is_active: bool | None = None
    config: dict | None = None


@router.patch("/{source_id}")
async def update_source(
    source_id: uuid.UUID,
    body: UpdateSourceRequest,
    _admin=Depends(get_current_admin_user),
    repo: SourceRepo = Depends(get_source_repo),
):
    """Update a source's config, tier, active state, etc."""
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    source = await repo.update_admin(source_id, **updates)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")

    return {
        "id": str(source.id),
        "name": source.name,
        "config": source.config,
        "is_active": source.is_active,
    }


@router.post("/{source_id}/test")
async def test_source(
    source_id: uuid.UUID,
    _admin=Depends(get_current_admin_user),
    repo: SourceRepo = Depends(get_source_repo),
):
    """Run a test collection for a single source."""
    source = await repo.get_by_id(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Source not found")

    collectors = create_collectors()
    collector = collectors.get(source.platform)
    if not collector:
        raise HTTPException(
            status_code=400,
            detail=f"No collector available for platform '{source.platform}'",
        )

    config = {
        "identifier": source.identifier,
        "hot_limit": (source.config or {}).get("hot_limit", 50),
        "new_limit": (source.config or {}).get("new_limit", 30),
    }
    if source.config:
        for key, value in source.config.items():
            if key not in config:
                config[key] = value

    t0 = time.monotonic()
    try:
        posts = await collector.collect(config)
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        # Update last_run stats
        await repo.update_last_run(
            source.id, status="success", post_count=len(posts), duration_ms=elapsed_ms,
        )

        return {
            "status": "success",
            "post_count": len(posts),
            "duration_ms": elapsed_ms,
            "posts": [
                {
                    "title": p.title[:200],
                    "url": p.url,
                    "score": p.score,
                    "num_comments": p.num_comments,
                    "source_id": p.source_id,
                }
                for p in posts
            ],
        }
    except Exception as e:
        import logging
        logging.getLogger(__name__).exception("Source test failed for %s", source.id)
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        error_type = type(e).__name__
        await repo.update_last_run(
            source.id, status="error", duration_ms=elapsed_ms, error=str(e)[:500],
        )
        return {
            "status": "error",
            "post_count": 0,
            "duration_ms": elapsed_ms,
            "error": f"Collection failed: {error_type}",
            "posts": [],
        }
