import uuid

from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity_link import OpportunityLink


class OpportunityLinkRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_related(self, opportunity_id: uuid.UUID) -> list[OpportunityLink]:
        """Get all links involving the given opportunity."""
        stmt = select(OpportunityLink).where(
            or_(
                OpportunityLink.opportunity_id_a == opportunity_id,
                OpportunityLink.opportunity_id_b == opportunity_id,
            )
        ).order_by(OpportunityLink.similarity_score.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        opportunity_id_a: uuid.UUID,
        opportunity_id_b: uuid.UUID,
        link_type: str,
        similarity_score: float = 0.0,
    ) -> OpportunityLink:
        link = OpportunityLink(
            opportunity_id_a=opportunity_id_a,
            opportunity_id_b=opportunity_id_b,
            link_type=link_type,
            similarity_score=similarity_score,
        )
        self.session.add(link)
        await self.session.commit()
        await self.session.refresh(link)
        return link
