import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import CollectedPost
from app.models.raw_post import RawPost


class RawPostRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def upsert_posts(self, posts: list[CollectedPost]) -> int:
        """Insert posts, skip duplicates by source_id. Return count of new posts."""
        new_count = 0
        for post in posts:
            stmt = (
                insert(RawPost)
                .values(
                    source=post.source,
                    source_id=post.source_id,
                    community=post.community,
                    language=post.language,
                    title=post.title,
                    content=post.content,
                    top_comments=post.top_comments,
                    url=post.url,
                    score=int(post.score) if post.score else 0,
                    num_comments=int(post.num_comments) if post.num_comments else 0,
                    author=post.author,
                    posted_at=datetime.fromtimestamp(float(post.posted_at), tz=timezone.utc),
                    collected_at=datetime.now(timezone.utc),
                    metadata_extra=post.metadata_extra,
                )
                .on_conflict_do_nothing(index_elements=["source_id"])
            )
            result = await self.session.execute(stmt)
            if result.rowcount > 0:
                new_count += 1
        await self.session.commit()
        return new_count

    async def get_posts_since(self, since: datetime) -> list[RawPost]:
        """Get all posts collected since a given time."""
        stmt = select(RawPost).where(RawPost.collected_at >= since)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_ids(self, ids: list[uuid.UUID]) -> list[RawPost]:
        """Get posts by their IDs."""
        stmt = select(RawPost).where(RawPost.id.in_(ids))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_stage1_results(
        self, run_id: uuid.UUID, results: dict[str, dict]
    ) -> None:
        """Batch update stage1 results on raw_posts.

        Args:
            run_id: The pipeline run ID.
            results: {source_id: {"passed": bool, "score": int, "pain_type": str}}
        """
        for source_id, result in results.items():
            stmt = (
                update(RawPost)
                .where(RawPost.source_id == source_id)
                .values(
                    stage1_run_id=run_id,
                    stage1_passed=result["passed"],
                    stage1_score=result.get("score"),
                    stage1_pain_type=result.get("pain_type"),
                )
            )
            await self.session.execute(stmt)
        await self.session.commit()

    async def get_stage1_passed(self, run_id: uuid.UUID) -> list[RawPost]:
        """Get all posts that passed stage1 in a given run."""
        stmt = select(RawPost).where(
            RawPost.stage1_run_id == run_id,
            RawPost.stage1_passed == True,  # noqa: E712
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_source_ids(self, source_ids: list[str], limit: int = 10) -> list[RawPost]:
        """Get posts by their source_id strings."""
        if not source_ids:
            return []
        stmt = (
            select(RawPost)
            .where(RawPost.source_id.in_(source_ids))
            .order_by(RawPost.posted_at.desc().nullslast())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_stage1_results(
        self, run_id: uuid.UUID, passed: bool | None = None, offset: int = 0, limit: int = 50
    ) -> list[RawPost]:
        """Get posts evaluated in stage1 for a run, optionally filtered by passed status."""
        conditions = [RawPost.stage1_run_id == run_id]
        if passed is not None:
            conditions.append(RawPost.stage1_passed == passed)
        stmt = (
            select(RawPost)
            .where(*conditions)
            .order_by(RawPost.stage1_score.desc().nullslast())
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_unevaluated_posts(
        self, run_id: uuid.UUID, source_ids: list[str]
    ) -> list[str]:
        """Get source_ids not yet evaluated in this run (for partial stage1 retry).

        Returns source_ids from the input list that have NOT been evaluated
        (i.e., do not have stage1_run_id set to the given run_id).
        """
        stmt = select(RawPost.source_id).where(
            RawPost.source_id.in_(source_ids),
            RawPost.stage1_run_id == run_id,
        )
        result = await self.session.execute(stmt)
        evaluated = {row[0] for row in result.all()}
        return [sid for sid in source_ids if sid not in evaluated]
