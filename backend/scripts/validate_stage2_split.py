"""Validate Stage 2 cluster split optimization using real production data.

Usage: cd backend && python scripts/validate_stage2_split.py /tmp/stage1_posts.json
"""
import asyncio
import json
import logging
import sys
import os
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


async def main():
    posts_path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/stage1_posts.json"
    with open(posts_path) as f:
        posts = json.load(f)
    logger.info(f"Loaded {len(posts)} posts from {posts_path}")

    from app.llm import get_llm_provider
    from app.llm.embedding_provider import EmbeddingProvider
    from app.analyzers.stage2_cluster import OpportunityClusterer, HAC_THRESHOLD, SPLIT_POST_THRESHOLD
    from app.config import settings

    llm = get_llm_provider()
    embedding = EmbeddingProvider(
        api_key=settings.qwen_api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )
    clusterer = OpportunityClusterer(llm=llm, embedding=embedding)

    max_clusters = settings.max_analysis_clusters
    logger.info(f"Config: HAC_THRESHOLD={HAC_THRESHOLD}, SPLIT_POST_THRESHOLD={SPLIT_POST_THRESHOLD}, max_clusters={max_clusters}")

    start = time.time()
    clusters = await clusterer.cluster(posts, max_clusters=max_clusters)
    elapsed = time.time() - start

    # === Report ===
    print("\n" + "=" * 80)
    print("STAGE 2 CLUSTER SPLIT VALIDATION REPORT")
    print("=" * 80)
    print(f"\nInput: {len(posts)} posts")
    print(f"Output: {len(clusters)} clusters")
    print(f"Time: {elapsed:.1f}s")
    print(f"Config: HAC_THRESHOLD={HAC_THRESHOLD}, SPLIT_POST_THRESHOLD={SPLIT_POST_THRESHOLD}")

    # Size distribution
    sizes = sorted([len(c.posts) for c in clusters], reverse=True)
    print(f"\nCluster sizes: {sizes}")
    print(f"Max cluster size: {max(sizes)}")
    print(f"Multi-post clusters: {sum(1 for s in sizes if s > 1)}")
    print(f"Single-post clusters: {sum(1 for s in sizes if s == 1)}")

    # Detailed cluster list
    print(f"\n{'─' * 80}")
    print("CLUSTERS (sorted by signal_score)")
    print(f"{'─' * 80}")
    for i, c in enumerate(clusters):
        print(f"\n[{i+1}] {c.title}")
        print(f"    Posts: {len(c.posts)} | Score: {c.signal_score:.1f} | Pain: {c.pain_type}")

        # Show source distribution
        sources = {}
        for p in c.posts:
            src = p.get("source", "?")
            sources[src] = sources.get(src, 0) + 1
        src_str = ", ".join(f"{k}:{v}" for k, v in sorted(sources.items(), key=lambda x: -x[1]))
        print(f"    Sources: {src_str}")

        # Show post titles (first 8)
        for j, p in enumerate(c.posts[:8]):
            title = p.get("title", "")[:70]
            src = p.get("source", "?")
            print(f"      [{src}] {title}")
        if len(c.posts) > 8:
            print(f"      ... and {len(c.posts) - 8} more")

    # Quality metrics
    print(f"\n{'=' * 80}")
    print("QUALITY METRICS")
    print(f"{'=' * 80}")

    # Check for potential super-clusters (>15 posts)
    super_clusters = [c for c in clusters if len(c.posts) > 15]
    if super_clusters:
        print(f"\n⚠ Super-clusters (>15 posts): {len(super_clusters)}")
        for c in super_clusters:
            print(f"  - {c.title} ({len(c.posts)} posts)")
    else:
        print(f"\n✓ No super-clusters (>15 posts)")

    # Check for clusters >8 posts (split threshold)
    large_clusters = [c for c in clusters if len(c.posts) > SPLIT_POST_THRESHOLD]
    if large_clusters:
        print(f"\n⚠ Clusters above split threshold (>{SPLIT_POST_THRESHOLD} posts): {len(large_clusters)}")
        for c in large_clusters:
            print(f"  - {c.title} ({len(c.posts)} posts)")
    else:
        print(f"\n✓ All clusters within split threshold (≤{SPLIT_POST_THRESHOLD} posts)")

    # Source diversity within clusters (potential red flag)
    print(f"\nSource diversity per cluster:")
    for c in clusters[:10]:
        sources = set(p.get("source", "?") for p in c.posts)
        diversity = len(sources) / len(c.posts) if c.posts else 0
        flag = "⚠" if diversity > 0.8 and len(c.posts) > 3 else "✓"
        print(f"  {flag} {c.title[:50]}: {len(sources)} sources / {len(c.posts)} posts")


if __name__ == "__main__":
    asyncio.run(main())
