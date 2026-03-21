"""One-time script to generate embeddings for existing opportunities."""
import asyncio
import logging
import sys

sys.path.insert(0, "src")

from app.config import settings
from app.llm.embedding_provider import EmbeddingProvider
from app.models.database import async_session
from app.repos.opportunity_embedding_repo import OpportunityEmbeddingRepo
from app.repos.opportunity_repo import OpportunityRepo
from app.services.embedding_service import EmbeddingService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BATCH_SIZE = 50


async def main():
    embedding_provider = EmbeddingProvider(
        api_key=settings.qwen_api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model=settings.embedding_model,
        dim=settings.embedding_dim,
        batch_size=settings.embedding_batch_size,
        concurrency=settings.embedding_concurrency,
    )

    async with async_session() as session:
        opp_repo = OpportunityRepo(session)
        emb_repo = OpportunityEmbeddingRepo(session)
        service = EmbeddingService(embedding_provider, emb_repo)

        offset = 0
        total_generated = 0

        while True:
            opps = await opp_repo.list_opportunities(
                sort_by="created_at",
                sort_desc=False,
                limit=BATCH_SIZE,
                offset=offset,
            )
            if not opps:
                break

            count = await service.generate_for_opportunities(opps)
            await session.commit()
            total_generated += count
            offset += BATCH_SIZE
            logger.info(f"Progress: processed {offset} opportunities, {total_generated} embeddings generated")

    logger.info(f"Done. Total embeddings generated: {total_generated}")


if __name__ == "__main__":
    asyncio.run(main())
