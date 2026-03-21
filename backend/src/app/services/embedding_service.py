"""Service for generating and managing opportunity embeddings."""

import logging

from app.llm.embedding_provider import EmbeddingProvider
from app.repos.opportunity_embedding_repo import OpportunityEmbeddingRepo

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Generates embeddings for opportunities, skipping unchanged ones."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        embedding_repo: OpportunityEmbeddingRepo,
    ):
        self._provider = embedding_provider
        self._repo = embedding_repo

    async def generate_for_opportunities(self, opportunities: list) -> int:
        """Generate embeddings for a list of Opportunity ORM objects.

        Skips opportunities whose source text has not changed (same hash).
        Returns the count of embeddings generated.
        """
        if not opportunities:
            return 0

        # Build source texts and check which ones need embedding
        to_embed: list[tuple] = []  # (opportunity, source_text, text_hash)

        for opp in opportunities:
            source_text = self._repo.build_source_text(opp)
            text_hash = self._repo.compute_hash(source_text)

            existing = await self._repo.get_by_opportunity_id(opp.id)
            if existing is not None and existing.source_text_hash == text_hash:
                logger.info(
                    "Skipping embedding for opportunity %s — unchanged", opp.id
                )
                continue

            to_embed.append((opp, source_text, text_hash))

        if not to_embed:
            logger.info("No opportunities need embedding updates")
            return 0

        # Batch embed all changed texts
        texts = [item[1] for item in to_embed]
        logger.info("Generating embeddings for %d opportunities", len(texts))
        embeddings = await self._provider.embed(texts)

        # Upsert each embedding
        for i, (opp, _source_text, text_hash) in enumerate(to_embed):
            await self._repo.upsert(
                opportunity_id=opp.id,
                embedding=embeddings[i],
                model_name=self._provider._model,
                source_text_hash=text_hash,
            )

        logger.info("Generated %d embeddings", len(to_embed))
        return len(to_embed)
