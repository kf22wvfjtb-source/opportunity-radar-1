import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity_snapshot import OpportunitySnapshot


class OpportunitySnapshotRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def bulk_create(self, snapshots: list[OpportunitySnapshot]) -> None:
        self.session.add_all(snapshots)
        await self.session.flush()

    async def list_by_opportunity(
        self, opportunity_id: uuid.UUID, days: int = 30,
    ) -> list[OpportunitySnapshot]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        stmt = (
            select(OpportunitySnapshot)
            .where(
                OpportunitySnapshot.opportunity_id == opportunity_id,
                OpportunitySnapshot.snapshot_date >= cutoff.date(),
            )
            .order_by(OpportunitySnapshot.snapshot_date.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_recent_for_opportunities(
        self,
        opportunity_ids: list[uuid.UUID],
        limit_per_opp: int = 7,
    ) -> dict[uuid.UUID, list[OpportunitySnapshot]]:
        if not opportunity_ids:
            return {}
        cutoff = datetime.now(timezone.utc) - timedelta(days=30)
        stmt = (
            select(OpportunitySnapshot)
            .where(
                OpportunitySnapshot.opportunity_id.in_(opportunity_ids),
                OpportunitySnapshot.snapshot_date >= cutoff.date(),
            )
            .order_by(
                OpportunitySnapshot.opportunity_id,
                OpportunitySnapshot.snapshot_date.asc(),
            )
        )
        result = await self.session.execute(stmt)
        grouped: dict[uuid.UUID, list[OpportunitySnapshot]] = defaultdict(list)
        for snap in result.scalars().all():
            if len(grouped[snap.opportunity_id]) < limit_per_opp:
                grouped[snap.opportunity_id].append(snap)
        return dict(grouped)

    async def get_latest(self, opportunity_id: uuid.UUID) -> OpportunitySnapshot | None:
        """Get the most recent snapshot for an opportunity."""
        stmt = (
            select(OpportunitySnapshot)
            .where(OpportunitySnapshot.opportunity_id == opportunity_id)
            .order_by(OpportunitySnapshot.snapshot_date.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, snapshot: OpportunitySnapshot) -> None:
        """Create a single snapshot."""
        self.session.add(snapshot)
        await self.session.flush()
