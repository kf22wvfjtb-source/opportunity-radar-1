import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.source import Source


class SourceRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, **kwargs) -> Source:
        source = Source(**kwargs)
        self.session.add(source)
        await self.session.commit()
        await self.session.refresh(source)
        return source

    async def list_active(
        self, user_id: uuid.UUID | None = None, platform: str | None = None
    ) -> list[Source]:
        stmt = select(Source).where(Source.is_active == True)  # noqa: E712
        if user_id is not None:
            stmt = stmt.where(Source.user_id == user_id)
        if platform:
            stmt = stmt.where(Source.platform == platform)
        stmt = stmt.order_by(Source.tier.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_all_active_sources(self) -> list[Source]:
        """List all active sources across all users (for shared pipeline collection).

        Deduplicates by (platform, identifier) — keeps the first match
        ordered by tier (lowest tier = highest priority).
        """
        stmt = (
            select(Source)
            .where(Source.is_active == True)  # noqa: E712
            .order_by(Source.tier.asc())
        )
        result = await self.session.execute(stmt)
        all_sources = result.scalars().all()

        seen: set[tuple[str, str]] = set()
        deduped: list[Source] = []
        for source in all_sources:
            key = (source.platform, source.identifier)
            if key not in seen:
                seen.add(key)
                deduped.append(source)
        return deduped

    async def update(
        self, id: uuid.UUID, user_id: uuid.UUID, **kwargs
    ) -> Source | None:
        stmt = select(Source).where(Source.id == id, Source.user_id == user_id)
        result = await self.session.execute(stmt)
        source = result.scalar_one_or_none()
        if source is None:
            return None
        for key, value in kwargs.items():
            setattr(source, key, value)
        await self.session.commit()
        await self.session.refresh(source)
        return source

    async def delete(self, id: uuid.UUID, user_id: uuid.UUID | None = None) -> bool:
        stmt = select(Source).where(Source.id == id)
        if user_id is not None:
            stmt = stmt.where(Source.user_id == user_id)
        result = await self.session.execute(stmt)
        source = result.scalar_one_or_none()
        if source:
            await self.session.delete(source)
            await self.session.commit()
            return True
        return False

    async def update_last_run(
        self,
        source_id: uuid.UUID,
        status: str,
        post_count: int = 0,
        duration_ms: int = 0,
        error: str | None = None,
    ) -> None:
        """Update last-run stats for a source."""
        stmt = select(Source).where(Source.id == source_id)
        result = await self.session.execute(stmt)
        source = result.scalar_one_or_none()
        if source:
            source.last_run_at = datetime.now(timezone.utc)
            source.last_run_post_count = post_count
            source.last_run_duration_ms = duration_ms
            source.last_run_status = status
            source.last_run_error = error
            await self.session.commit()

    async def get_by_id(self, source_id: uuid.UUID) -> Source | None:
        stmt = select(Source).where(Source.id == source_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_admin(self, source_id: uuid.UUID, **kwargs) -> Source | None:
        """Update a source without user_id check (admin)."""
        source = await self.get_by_id(source_id)
        if source is None:
            return None
        for key, value in kwargs.items():
            setattr(source, key, value)
        await self.session.commit()
        await self.session.refresh(source)
        return source

    async def list_all(self, user_id: uuid.UUID | None = None) -> list[Source]:
        stmt = select(Source)
        if user_id is not None:
            stmt = stmt.where(Source.user_id == user_id)
        stmt = stmt.order_by(Source.tier.asc(), Source.name.asc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
