import hashlib
import uuid

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity import Opportunity
from app.models.opportunity_embedding import OpportunityEmbedding


class OpportunityEmbeddingRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    @staticmethod
    def build_source_text(opp) -> str:
        """Concatenate opportunity text fields for embedding, skipping None values."""
        parts = [
            v
            for v in [opp.title, opp.one_liner, opp.pain_description, opp.category]
            if v is not None
        ]
        return "\n".join(parts)

    @staticmethod
    def compute_hash(text: str) -> str:
        """Return SHA-256 hex digest of the given text."""
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    async def get_by_opportunity_id(
        self, opportunity_id: uuid.UUID
    ) -> OpportunityEmbedding | None:
        stmt = select(OpportunityEmbedding).where(
            OpportunityEmbedding.opportunity_id == opportunity_id
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert(
        self,
        opportunity_id: uuid.UUID,
        embedding: np.ndarray,
        model_name: str,
        source_text_hash: str,
    ) -> OpportunityEmbedding:
        """Insert or update an embedding for an opportunity."""
        # Check for existing record
        existing = await self.get_by_opportunity_id(opportunity_id)

        if existing is not None:
            existing.embedding = embedding.tolist()
            existing.model_name = model_name
            existing.source_text_hash = source_text_hash
        else:
            existing = OpportunityEmbedding(
                opportunity_id=opportunity_id,
                embedding=embedding.tolist(),
                model_name=model_name,
                source_text_hash=source_text_hash,
            )
            self.session.add(existing)

        await self.session.flush()
        return existing

    async def get_missing_opportunity_ids(
        self, opportunity_ids: list[uuid.UUID]
    ) -> list[uuid.UUID]:
        """Return IDs from input that don't have embeddings yet."""
        if not opportunity_ids:
            return []

        stmt = select(OpportunityEmbedding.opportunity_id).where(
            OpportunityEmbedding.opportunity_id.in_(opportunity_ids)
        )
        result = await self.session.execute(stmt)
        existing_ids = set(result.scalars().all())

        return [oid for oid in opportunity_ids if oid not in existing_ids]

    async def search_similar(
        self,
        query_embedding: list[float],
        user_id: uuid.UUID,
        limit: int = 20,
        category: str | None = None,
        status: str | None = None,
        min_score: float | None = None,
    ) -> list[tuple[uuid.UUID, float]]:
        """Search for similar opportunities using pgvector cosine distance.

        Returns (opportunity_id, distance) pairs ordered by distance ASC.
        """
        distance = OpportunityEmbedding.embedding.cosine_distance(query_embedding)

        stmt = (
            select(OpportunityEmbedding.opportunity_id, distance)
            .join(
                Opportunity,
                Opportunity.id == OpportunityEmbedding.opportunity_id,
            )
            .where(Opportunity.user_id == user_id)
        )

        if category is not None:
            stmt = stmt.where(Opportunity.category == category)
        if status is not None:
            stmt = stmt.where(Opportunity.status == status)
        if min_score is not None:
            stmt = stmt.where(Opportunity.overall_score >= min_score)

        stmt = stmt.order_by(distance.asc()).limit(limit)

        result = await self.session.execute(stmt)
        return [(row[0], row[1]) for row in result.all()]

    async def delete_by_opportunity_id(self, opportunity_id: uuid.UUID) -> None:
        """Delete embedding for a given opportunity."""
        stmt = delete(OpportunityEmbedding).where(
            OpportunityEmbedding.opportunity_id == opportunity_id
        )
        await self.session.execute(stmt)
        await self.session.flush()
