import uuid
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, func, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity import Opportunity

# Valid column names for Opportunity – used to strip unexpected keys
# (e.g. extra fields hallucinated by the LLM) before constructing instances.
_VALID_COLUMNS: set[str] = {
    c.key for c in Opportunity.__table__.columns
}


def _strip_unknown(data: dict) -> dict:
    """Return a copy of *data* with only keys that map to Opportunity columns."""
    return {k: v for k, v in data.items() if k in _VALID_COLUMNS}


class OpportunityRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, **kwargs) -> Opportunity:
        opp = Opportunity(**_strip_unknown(kwargs))
        self.session.add(opp)
        await self.session.commit()
        await self.session.refresh(opp)
        return opp

    async def delete_by_user_and_run(self, user_id: uuid.UUID, run_id: uuid.UUID) -> int:
        """Delete all opportunities for a user in a specific run. Returns count deleted."""
        stmt = delete(Opportunity).where(
            Opportunity.user_id == user_id,
            Opportunity.run_id == run_id,
        )
        result = await self.session.execute(stmt)
        await self.session.commit()
        return result.rowcount

    async def create_many(self, opportunities: list[dict]) -> list[Opportunity]:
        objs = [Opportunity(**_strip_unknown(data)) for data in opportunities]
        self.session.add_all(objs)
        await self.session.commit()
        for obj in objs:
            await self.session.refresh(obj)
        return objs

    async def get_by_id(self, id: uuid.UUID) -> Opportunity | None:
        stmt = select(Opportunity).where(Opportunity.id == id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id_for_user(self, id: uuid.UUID, user_id: uuid.UUID) -> Opportunity | None:
        stmt = select(Opportunity).where(Opportunity.id == id, Opportunity.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_opportunities(
        self,
        user_id: uuid.UUID | None = None,
        category: str | None = None,
        status: str | None = None,
        min_score: float | None = None,
        pain_type: str | None = None,
        platform: str | None = None,
        trend_direction: str | None = None,
        exclude_ids: list[uuid.UUID] | None = None,
        sort_by: str = "overall_score",
        sort_desc: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Opportunity]:
        stmt = select(Opportunity)
        if user_id is not None:
            stmt = stmt.where(Opportunity.user_id == user_id)
        if category:
            stmt = stmt.where(Opportunity.category == category)
        if status:
            stmt = stmt.where(Opportunity.status == status)
        if min_score is not None:
            stmt = stmt.where(Opportunity.overall_score >= min_score)
        if pain_type:
            stmt = stmt.where(Opportunity.pain_type == pain_type)
        if trend_direction:
            stmt = stmt.where(Opportunity.trend_direction == trend_direction)
        if platform:
            stmt = stmt.where(
                Opportunity.source_platforms.has_key(platform)  # noqa: W601
            )
        if exclude_ids:
            stmt = stmt.where(~Opportunity.id.in_(exclude_ids))

        _SORTABLE = {"overall_score", "created_at", "title", "status", "category", "occurrence_count", "last_seen_at"}
        if sort_by not in _SORTABLE:
            sort_by = "overall_score"
        sort_col = getattr(Opportunity, sort_by)
        stmt = stmt.order_by(sort_col.desc() if sort_desc else sort_col.asc())
        stmt = stmt.limit(limit).offset(offset)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_trending(
        self,
        user_id: uuid.UUID | None = None,
        days: int = 7,
        direction: str | None = None,
        limit: int = 20,
    ) -> list[Opportunity]:
        """List opportunities by trend, optionally filtered by direction."""
        from datetime import timedelta

        since = datetime.now(timezone.utc) - timedelta(days=days)
        stmt = select(Opportunity).where(Opportunity.created_at >= since)

        if user_id is not None:
            stmt = stmt.where(Opportunity.user_id == user_id)
        if direction:
            stmt = stmt.where(Opportunity.trend_direction == direction)

        stmt = stmt.order_by(
            Opportunity.occurrence_count.desc(),
            Opportunity.overall_score.desc(),
        )
        stmt = stmt.limit(limit)

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_status(self, id: uuid.UUID, status: str, user_id: uuid.UUID | None = None) -> Opportunity | None:
        if user_id is not None:
            opp = await self.get_by_id_for_user(id, user_id)
        else:
            opp = await self.get_by_id(id)
        if opp:
            opp.status = status
            await self.session.commit()
            await self.session.refresh(opp)
        return opp

    async def get_by_ids(self, ids: list[uuid.UUID], user_id: uuid.UUID | None = None) -> list[Opportunity]:
        if not ids:
            return []
        stmt = select(Opportunity).where(Opportunity.id.in_(ids))
        if user_id is not None:
            # Include both user-owned and public (user_id=NULL) opportunities
            stmt = stmt.where(
                (Opportunity.user_id == user_id) | (Opportunity.user_id.is_(None))
            )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count(self, user_id: uuid.UUID | None = None, status: str | None = None) -> int:
        stmt = select(func.count(Opportunity.id))
        if user_id is not None:
            stmt = stmt.where(Opportunity.user_id == user_id)
        if status:
            stmt = stmt.where(Opportunity.status == status)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def count_by_platform(self, user_id: uuid.UUID | None = None) -> dict[str, int]:
        """Count opportunities grouped by platform from source_platforms JSONB."""
        stmt = select(Opportunity.source_platforms).where(
            Opportunity.source_platforms.isnot(None)
        )
        if user_id is not None:
            stmt = stmt.where(Opportunity.user_id == user_id)
        result = await self.session.execute(stmt)
        platform_counts: dict[str, int] = {}
        for (platforms,) in result:
            if platforms:
                for p in platforms:
                    platform_counts[p] = platform_counts.get(p, 0) + 1
        return platform_counts

    async def count_by_category(self, user_id: uuid.UUID) -> dict[str, int]:
        """Count opportunities grouped by category for a user."""
        stmt = (
            select(Opportunity.category, func.count(Opportunity.id))
            .where(Opportunity.user_id == user_id)
            .where(Opportunity.category.isnot(None))
            .group_by(Opportunity.category)
        )
        result = await self.session.execute(stmt)
        return {cat: count for cat, count in result}

    async def list_starred(self, user_id: uuid.UUID, limit: int = 50, offset: int = 0) -> list[Opportunity]:
        """Get all starred/interested opportunities for a user, ordered by most recently seen."""
        stmt = (
            select(Opportunity)
            .where(Opportunity.user_id == user_id, Opportunity.status.in_(("starred", "interested")))
            .order_by(Opportunity.last_seen_at.desc().nullslast(), Opportunity.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_recent_titles(self, user_id: uuid.UUID, days: int = 30) -> list[dict]:
        """Get recent opportunity titles for historical matching."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        stmt = (
            select(
                Opportunity.id, Opportunity.title, Opportunity.one_liner,
                Opportunity.occurrence_count, Opportunity.last_seen_at, Opportunity.first_seen_at,
            )
            .where(Opportunity.user_id == user_id, Opportunity.created_at >= cutoff)
            .order_by(Opportunity.last_seen_at.desc().nullslast())
            .limit(200)
        )
        result = await self.session.execute(stmt)
        return [
            {"id": str(row.id), "title": row.title, "one_liner": row.one_liner or "",
             "occurrence_count": row.occurrence_count or 1,
             "last_seen_at": str(row.last_seen_at) if row.last_seen_at else None,
             "first_seen_at": str(row.first_seen_at) if row.first_seen_at else None}
            for row in result.all()
        ]

    async def update_occurrence(self, opp_id: uuid.UUID, occurrence_count: int, last_seen_at) -> None:
        """Update occurrence tracking fields on a matched opportunity."""
        stmt = update(Opportunity).where(Opportunity.id == opp_id).values(
            occurrence_count=occurrence_count, last_seen_at=last_seen_at,
        )
        await self.session.execute(stmt)
        await self.session.flush()

    # ── Tracked refresh methods ──

    async def get_users_with_starred(self) -> list[uuid.UUID]:
        """Get distinct user IDs that have at least one starred/interested opportunity."""
        stmt = (
            select(Opportunity.user_id)
            .where(
                Opportunity.status.in_(("starred", "interested")),
                Opportunity.user_id.is_not(None),
            )
            .distinct()
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_tracked_refresh(
        self,
        opp_id: uuid.UUID,
        source_posts: list[str],
        data_signals: dict,
        source_platforms: dict,
        occurrence_count: int,
        trend_direction: str,
        cross_platform_count: int,
        last_seen_at: datetime,
    ) -> None:
        """Bulk-update trend-related fields on a tracked opportunity."""
        stmt = (
            update(Opportunity)
            .where(Opportunity.id == opp_id)
            .values(
                source_posts=source_posts,
                data_signals=data_signals,
                source_platforms=source_platforms,
                occurrence_count=occurrence_count,
                trend_direction=trend_direction,
                cross_platform_count=cross_platform_count,
                last_seen_at=last_seen_at,
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()
