import uuid

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback import OpportunityFeedback


class FeedbackRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        opportunity_id: uuid.UUID,
        action: str,
        reason: str | None = None,
        user_id: uuid.UUID | None = None,
    ) -> OpportunityFeedback:
        fb = OpportunityFeedback(
            user_id=user_id,
            opportunity_id=opportunity_id,
            action=action,
            reason=reason,
        )
        self.session.add(fb)
        await self.session.commit()
        await self.session.refresh(fb)
        return fb

    async def get_all(self, user_id: uuid.UUID | None = None) -> list[OpportunityFeedback]:
        stmt = select(OpportunityFeedback).order_by(
            OpportunityFeedback.created_at.desc()
        )
        if user_id is not None:
            stmt = stmt.where(OpportunityFeedback.user_id == user_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_since(self, since_version: int, user_id: uuid.UUID | None = None) -> int:
        stmt = select(func.count(OpportunityFeedback.id))
        if user_id is not None:
            stmt = stmt.where(OpportunityFeedback.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def count_total(self, user_id: uuid.UUID | None = None) -> int:
        stmt = select(func.count(OpportunityFeedback.id))
        if user_id is not None:
            stmt = stmt.where(OpportunityFeedback.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one()
