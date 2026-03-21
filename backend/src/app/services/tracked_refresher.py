"""Tracked Opportunity Refresh — independent async job.

Runs after nightly pipeline to refresh trend data for starred opportunities:
- Discovers new related posts via embedding similarity
- Recalculates data_signals
- Writes daily snapshots (carry-forward if no new data)
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections import Counter
from datetime import datetime, timezone
from app.config import beijing_today
from typing import Callable

import numpy as np
from langfuse import observe
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity_snapshot import OpportunitySnapshot
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo
from app.repos.pipeline_run_repo import PipelineRunRepo
from app.repos.raw_post_repo import RawPostRepo
from app.repos.opportunity_embedding_repo import OpportunityEmbeddingRepo
from app.llm.embedding_provider import EmbeddingProvider

logger = logging.getLogger(__name__)

# Type alias: async context manager factory that yields AsyncSession
SessionFactory = Callable[..., "asyncio.AbstractAsyncContextManager[AsyncSession]"]


class TrackedRefresher:
    def __init__(
        self,
        session_factory: SessionFactory,
        embedding_provider: EmbeddingProvider,
        concurrency: int = 10,
        similarity_threshold: float = 0.75,
    ):
        self._session_factory = session_factory
        self._embedding_provider = embedding_provider
        self._concurrency = concurrency
        self._similarity_threshold = similarity_threshold

    @observe(name="tracked_refresh")
    async def run(self) -> dict:
        """Entry point. Returns summary dict."""
        # Phase 1: Shared preparation (read-only, single session)
        async with self._session_factory() as session:
            run = await PipelineRunRepo(session).get_latest_completed_today()
            if not run:
                logger.info("Tracked refresh: no completed pipeline run today, skipping")
                return {"status": "skipped", "reason": "no_pipeline_run"}

            user_ids = await OpportunityRepo(session).get_users_with_starred()
            if not user_ids:
                logger.info("Tracked refresh: no users with starred opportunities, skipping")
                return {"status": "skipped", "reason": "no_starred"}

            stage1_posts = await RawPostRepo(session).get_stage1_passed(run.id)
            if not stage1_posts:
                logger.info("Tracked refresh: no stage1 posts, writing carry-forward snapshots only")

        post_embeddings = await self._compute_post_embeddings(stage1_posts)

        logger.info(
            "Tracked refresh Phase 1 done: %d posts, %d embeddings, %d users",
            len(stage1_posts), len(post_embeddings), len(user_ids),
        )

        # Phase 2: Per-user concurrent refresh (independent session per user)
        sem = asyncio.Semaphore(self._concurrency)
        stats = {"users": 0, "opps_refreshed": 0, "new_posts_found": 0, "snapshots_created": 0}

        async def _process_user(uid: uuid.UUID):
            async with sem:
                try:
                    user_stats = await self._refresh_user(uid, run.id, stage1_posts, post_embeddings)
                    stats["users"] += 1
                    stats["opps_refreshed"] += user_stats["opps"]
                    stats["new_posts_found"] += user_stats["new_posts"]
                    stats["snapshots_created"] += user_stats["snapshots"]
                except Exception:
                    logger.exception("Tracked refresh failed for user %s", uid)

        await asyncio.gather(*[_process_user(uid) for uid in user_ids])

        logger.info("Tracked refresh completed: %s", stats)
        return {"status": "completed", **stats}

    async def _compute_post_embeddings(self, posts: list) -> dict[str, np.ndarray]:
        """Compute embeddings for Stage 1 posts. Returns {source_id: embedding}."""
        if not posts:
            return {}

        texts = [(p.title or "") + " " + (p.content or "")[:500] for p in posts]
        source_ids = [p.source_id for p in posts]

        embeddings = await self._embedding_provider.embed(texts)

        return {sid: embeddings[i] for i, sid in enumerate(source_ids)}

    async def _refresh_user(
        self,
        user_id: uuid.UUID,
        run_id: uuid.UUID,
        stage1_posts: list,
        post_embeddings: dict[str, np.ndarray],
    ) -> dict:
        """Refresh all starred opportunities for one user (own session)."""
        async with self._session_factory() as session:
            opp_repo = OpportunityRepo(session)
            snapshot_repo = OpportunitySnapshotRepo(session)
            raw_post_repo = RawPostRepo(session)
            embedding_repo = OpportunityEmbeddingRepo(session)

            starred = await opp_repo.list_starred(user_id, limit=200)
            if not starred:
                return {"opps": 0, "new_posts": 0, "snapshots": 0}

            # Batch-load opportunity embeddings
            opp_ids = [opp.id for opp in starred]
            opp_embeddings = await self._load_opp_embeddings(opp_ids, embedding_repo)

            user_stats = {"opps": 0, "new_posts": 0, "snapshots": 0}

            for opp in starred:
                try:
                    opp_emb = opp_embeddings.get(opp.id)
                    new_posts = []

                    if opp_emb is not None and stage1_posts:
                        new_posts = self._find_new_posts(opp, opp_emb, stage1_posts, post_embeddings)

                    if new_posts:
                        await self._apply_new_posts(opp, new_posts, run_id, opp_repo, raw_post_repo)
                        user_stats["new_posts"] += len(new_posts)

                    snapshot_created = await self._ensure_snapshot(
                        opp.id, run_id,
                        self._compute_data_signals(
                            await raw_post_repo.get_by_source_ids(opp.source_posts or [], limit=500)
                        ) if new_posts else None,
                        opp.overall_score,
                        snapshot_repo,
                    )
                    if snapshot_created:
                        user_stats["snapshots"] += 1

                    user_stats["opps"] += 1
                except Exception:
                    logger.exception("Tracked refresh failed for opp %s", opp.id)

            await session.commit()

        return user_stats

    async def _load_opp_embeddings(
        self, opp_ids: list[uuid.UUID], embedding_repo: OpportunityEmbeddingRepo,
    ) -> dict[uuid.UUID, np.ndarray]:
        """Load existing embeddings for opportunities from DB."""
        result = {}
        for opp_id in opp_ids:
            emb = await embedding_repo.get_by_opportunity_id(opp_id)
            if emb is not None:
                result[opp_id] = np.array(emb.embedding, dtype=np.float32)
        return result

    def _find_new_posts(
        self,
        opp,
        opp_embedding: np.ndarray,
        stage1_posts: list,
        post_embeddings: dict[str, np.ndarray],
    ) -> list:
        """Find Stage 1 posts similar to an opportunity but not already in its source_posts."""
        existing = set(opp.source_posts or [])
        opp_norm = opp_embedding / (np.linalg.norm(opp_embedding) + 1e-10)

        matches = []
        for post in stage1_posts:
            if post.source_id in existing:
                continue
            post_emb = post_embeddings.get(post.source_id)
            if post_emb is None:
                continue
            post_norm = post_emb / (np.linalg.norm(post_emb) + 1e-10)
            similarity = float(np.dot(opp_norm, post_norm))
            if similarity >= self._similarity_threshold:
                matches.append(post)

        return matches

    async def _apply_new_posts(
        self, opp, new_posts: list, run_id: uuid.UUID,
        opp_repo: OpportunityRepo, raw_post_repo: RawPostRepo,
    ) -> None:
        """Append new posts and update trend fields on opportunity."""
        updated_source_posts = list(opp.source_posts or []) + [p.source_id for p in new_posts]

        # Fetch all posts to recompute signals
        all_posts = await raw_post_repo.get_by_source_ids(updated_source_posts, limit=500)
        signals = self._compute_data_signals(all_posts)

        new_occurrence = (opp.occurrence_count or 1) + 1
        trend_dir = self._compute_trend_direction(new_occurrence)

        await opp_repo.update_tracked_refresh(
            opp_id=opp.id,
            source_posts=updated_source_posts,
            data_signals=signals,
            source_platforms=signals["platforms"],
            occurrence_count=new_occurrence,
            trend_direction=trend_dir,
            cross_platform_count=signals["platform_count"],
            last_seen_at=datetime.now(timezone.utc),
        )

        # Update in-memory object for snapshot
        opp.source_posts = updated_source_posts
        opp.occurrence_count = new_occurrence

    @staticmethod
    def _compute_data_signals(posts: list) -> dict:
        """Aggregate metrics from raw posts."""
        platforms = dict(Counter(p.source for p in posts))
        return {
            "post_count": len(posts),
            "total_upvotes": sum(p.score or 0 for p in posts),
            "total_comments": sum(p.num_comments or 0 for p in posts),
            "platform_count": len(platforms),
            "platforms": platforms,
        }

    @staticmethod
    def _compute_trend_direction(occurrence_count: int) -> str:
        if occurrence_count >= 4:
            return "rising"
        elif occurrence_count >= 2:
            return "stable"
        return "new"

    async def _ensure_snapshot(
        self,
        opp_id: uuid.UUID,
        run_id: uuid.UUID,
        data_signals: dict | None,
        overall_score: float | None,
        snapshot_repo: OpportunitySnapshotRepo,
    ) -> bool:
        """Create today's snapshot. Carry forward if no new data. Returns True if created."""
        last = await snapshot_repo.get_latest(opp_id)

        # Already has snapshot for today — skip
        if last and last.snapshot_date == beijing_today():
            return False

        if data_signals:
            # New data available
            snap = OpportunitySnapshot(
                opportunity_id=opp_id,
                run_id=run_id,
                snapshot_date=beijing_today(),
                overall_score=overall_score,
                post_count=data_signals["post_count"],
                total_upvotes=data_signals["total_upvotes"],
                total_comments=data_signals["total_comments"],
                platform_count=data_signals["platform_count"],
            )
        elif last:
            # Carry forward last snapshot
            snap = OpportunitySnapshot(
                opportunity_id=opp_id,
                run_id=run_id,
                snapshot_date=beijing_today(),
                overall_score=last.overall_score,
                post_count=last.post_count,
                total_upvotes=last.total_upvotes,
                total_comments=last.total_comments,
                platform_count=last.platform_count,
            )
        else:
            # No previous snapshot and no new data — nothing to do
            return False

        try:
            async with snapshot_repo.session.begin_nested():
                await snapshot_repo.create(snap)
            return True
        except IntegrityError:
            # Unique constraint (opportunity_id, run_id) — snapshot already exists
            return False
