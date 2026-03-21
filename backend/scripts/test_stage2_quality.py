"""
Stage 2 clustering quality test with real historical data.

Loads recent posts from DB → Stage 1 filter → Stage 2 cluster.
Skips collection entirely.
"""
import asyncio
import logging
import sys
import time
from datetime import datetime, timezone, timedelta

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("stage2_test")

for name in ("httpx", "httpcore", "hpack", "urllib3"):
    logging.getLogger(name).setLevel(logging.WARNING)


async def main():
    from app.models.database import async_session
    from app.models.raw_post import RawPost
    from app.llm import get_llm_provider
    from app.llm.embedding_provider import EmbeddingProvider
    from app.config import settings
    from app.analyzers.stage1_filter import RoughFilter
    from app.analyzers.stage2_cluster import OpportunityClusterer
    from sqlalchemy import select, func

    # --- Load posts from DB ---
    async with async_session() as session:
        # Check total count
        count_stmt = select(func.count()).select_from(RawPost)
        total_in_db = (await session.execute(count_stmt)).scalar()
        logger.info(f"Total posts in DB: {total_in_db}")

        # Load most recent single pipeline run (UTC 23:00 = Beijing 07:00)
        # Find the latest scheduled run boundary
        since = datetime.now(timezone.utc) - timedelta(hours=26)
        stmt = select(RawPost).where(RawPost.collected_at >= since).order_by(RawPost.collected_at.desc())
        result = await session.execute(stmt)
        raw_posts = list(result.scalars().all())

    if not raw_posts:
        # Fallback: load most recent 1000
        logger.info("No recent posts, loading last 1000")
        async with async_session() as session:
            stmt = select(RawPost).order_by(RawPost.collected_at.desc()).limit(1000)
            result = await session.execute(stmt)
            raw_posts = list(result.scalars().all())

    logger.info(f"Loaded {len(raw_posts)} posts from DB")

    # Source breakdown
    source_counts: dict[str, int] = {}
    for p in raw_posts:
        source_counts[p.source] = source_counts.get(p.source, 0) + 1
    logger.info(f"Sources: {source_counts}")

    # Convert to dicts for Stage 1
    posts_for_filter = [
        {
            "source_id": p.source_id,
            "source": p.source,
            "community": p.community,
            "language": p.language,
            "title": p.title,
            "content": p.content or "",
            "top_comments": p.top_comments or [],
            "url": p.url or "",
            "score": p.score,
            "num_comments": p.num_comments,
            "author": p.author,
            "posted_at": p.posted_at,
        }
        for p in raw_posts
    ]

    llm = get_llm_provider()

    # --- Stage 1: Filter ---
    logger.info("")
    logger.info("=" * 60)
    logger.info(f"STAGE 1: Filtering {len(posts_for_filter)} posts")
    logger.info("=" * 60)
    t0 = time.monotonic()
    rough_filter = RoughFilter(llm=llm)
    filtered = await rough_filter.filter_batch(posts_for_filter)
    t1 = time.monotonic()
    logger.info(f"Stage 1 done: {len(filtered)}/{len(posts_for_filter)} passed ({t1-t0:.1f}s)")

    if not filtered:
        logger.error("No posts passed filter")
        return

    # --- Stage 2: Cluster ---
    logger.info("")
    logger.info("=" * 60)
    logger.info(f"STAGE 2: Clustering {len(filtered)} filtered posts")
    logger.info("=" * 60)

    embedding = EmbeddingProvider(
        api_key=settings.qwen_api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model=settings.embedding_model,
        dim=settings.embedding_dim,
        batch_size=settings.embedding_batch_size,
        concurrency=settings.embedding_concurrency,
    )
    clusterer = OpportunityClusterer(llm=llm, embedding=embedding)

    t2 = time.monotonic()
    clusters = await clusterer.cluster(filtered)
    t3 = time.monotonic()
    logger.info(f"Stage 2 done: {len(clusters)} clusters ({t3-t2:.1f}s)")

    # --- Results ---
    multi_clusters = sorted([c for c in clusters if len(c.posts) > 1], key=lambda x: len(x.posts), reverse=True)
    single_clusters = [c for c in clusters if len(c.posts) == 1]
    sizes = sorted([len(c.posts) for c in clusters], reverse=True)

    logger.info("")
    logger.info("=" * 60)
    logger.info("RESULTS SUMMARY")
    logger.info("=" * 60)
    logger.info(f"Input posts:         {len(posts_for_filter)}")
    logger.info(f"After Stage 1:       {len(filtered)}")
    logger.info(f"Total clusters:      {len(clusters)}")
    logger.info(f"  Multi-post:        {len(multi_clusters)}")
    logger.info(f"  Single-post:       {len(single_clusters)}")
    logger.info(f"Cluster sizes (top): {sizes[:20]}")
    if multi_clusters:
        posts_in_multi = sum(len(c.posts) for c in multi_clusters)
        logger.info(f"Posts in multi-clusters: {posts_in_multi}/{len(filtered)} ({100*posts_in_multi/len(filtered):.0f}%)")
    logger.info(f"Compression: {len(posts_for_filter)} → {len(filtered)} → {len(clusters)}")
    logger.info(f"Time: Stage1={t1-t0:.1f}s, Stage2={t3-t2:.1f}s")

    # --- Multi-post clusters detail ---
    logger.info("")
    logger.info("=" * 60)
    logger.info(f"MULTI-POST CLUSTERS ({len(multi_clusters)})")
    logger.info("=" * 60)
    for i, c in enumerate(multi_clusters):
        logger.info("")
        logger.info(f"━━━ Cluster {i+1}: {c.title} ({len(c.posts)} posts) ━━━")
        logger.info(f"    Summary: {c.summary}")
        logger.info(f"    Pain type: {c.pain_type}")
        for j, p in enumerate(c.posts):
            platform = p.get("source", "?")
            community = p.get("community", "")
            title = p.get("title", "?")[:90]
            logger.info(f"    [{j}] [{platform}/{community}] {title}")

    # --- Single-post sample ---
    logger.info("")
    logger.info("=" * 60)
    logger.info(f"SINGLE-POST CLUSTERS (first 30 of {len(single_clusters)})")
    logger.info("=" * 60)
    for c in single_clusters[:30]:
        p = c.posts[0]
        logger.info(f"  [{p.get('source','?')}] {c.title[:90]}")


if __name__ == "__main__":
    asyncio.run(main())
