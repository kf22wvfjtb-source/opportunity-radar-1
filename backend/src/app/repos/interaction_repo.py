import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_interaction import UserInteraction


class InteractionRepo:
    ACTION_WEIGHTS = {
        "view": 0.3,
        "dwell": 0.7,
        "click_source": 0.7,
        "star": 1.0,
        "dismiss": -1.0,
    }

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: uuid.UUID,
        opportunity_id: uuid.UUID,
        action: str,
        metadata: dict | None = None,
    ) -> UserInteraction:
        interaction = UserInteraction(
            user_id=user_id,
            opportunity_id=opportunity_id,
            action=action,
            metadata_=metadata,
        )
        self.session.add(interaction)
        await self.session.commit()
        await self.session.refresh(interaction)
        return interaction

    async def get_since(
        self, user_id: uuid.UUID, since: datetime
    ) -> list[UserInteraction]:
        stmt = (
            select(UserInteraction)
            .where(
                UserInteraction.user_id == user_id,
                UserInteraction.created_at >= since,
            )
            .order_by(UserInteraction.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_last_view(
        self, user_id: uuid.UUID, opportunity_id: uuid.UUID
    ) -> datetime | None:
        """Return the timestamp of the user's most recent 'view' of this opportunity."""
        stmt = (
            select(UserInteraction.created_at)
            .where(
                UserInteraction.user_id == user_id,
                UserInteraction.opportunity_id == opportunity_id,
                UserInteraction.action == "view",
            )
            .order_by(UserInteraction.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def aggregate_category_signals(
        self, user_id: uuid.UUID, since: datetime
    ) -> dict[str, float]:
        """Aggregate interaction signals by opportunity category.

        Returns {category: net_signal_score} where positive = interest,
        negative = disinterest. Capped at +/-2.0 per category to prevent
        runaway reinforcement.
        """
        from app.models.opportunity import Opportunity

        stmt = (
            select(Opportunity.category, UserInteraction.action)
            .join(Opportunity, UserInteraction.opportunity_id == Opportunity.id)
            .where(
                UserInteraction.user_id == user_id,
                UserInteraction.created_at >= since,
            )
        )
        result = await self.session.execute(stmt)

        category_scores: dict[str, float] = {}
        for category, action in result:
            if not category:
                continue
            weight = self.ACTION_WEIGHTS.get(action, 0)
            category_scores[category] = category_scores.get(category, 0) + weight

        # Cap at +/-2.0 per category (anti-reinforcement safeguard)
        for cat in category_scores:
            category_scores[cat] = max(-2.0, min(2.0, category_scores[cat]))

        return category_scores

    async def count_unprocessed_for_learning(self, user_id: uuid.UUID) -> int:
        """Count interactions not yet processed by the learning system."""
        from sqlalchemy import func
        stmt = (
            select(func.count(UserInteraction.id))
            .where(
                UserInteraction.user_id == user_id,
                UserInteraction.learning_processed_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def get_unprocessed_for_learning(
        self, user_id: uuid.UUID
    ) -> list[UserInteraction]:
        """Fetch interactions not yet processed by the learning system."""
        stmt = (
            select(UserInteraction)
            .where(
                UserInteraction.user_id == user_id,
                UserInteraction.learning_processed_at.is_(None),
            )
            .order_by(UserInteraction.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_unprocessed_with_opportunity_context(
        self, user_id: uuid.UUID
    ) -> list[tuple]:
        """Fetch unprocessed interactions with opportunity category and title."""
        from app.models.opportunity import Opportunity
        stmt = (
            select(
                UserInteraction,
                Opportunity.category,
                Opportunity.title,
            )
            .join(Opportunity, UserInteraction.opportunity_id == Opportunity.id)
            .where(
                UserInteraction.user_id == user_id,
                UserInteraction.learning_processed_at.is_(None),
            )
            .order_by(UserInteraction.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return result.all()

    async def mark_processed_for_learning(
        self, interaction_ids: list[uuid.UUID]
    ) -> None:
        """Mark interactions as processed by the learning system."""
        if not interaction_ids:
            return
        from datetime import timezone
        stmt = (
            update(UserInteraction)
            .where(UserInteraction.id.in_(interaction_ids))
            .values(learning_processed_at=datetime.now(timezone.utc))
        )
        await self.session.execute(stmt)
        await self.session.commit()
