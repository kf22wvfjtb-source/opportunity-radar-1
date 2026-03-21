"""
Detailed cluster analysis — runs Stage 0-2 and dumps every cluster
with all posts for quality review.
"""
import asyncio
import logging
import sys
import time
import json

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
for noisy in ("httpx", "httpcore", "hpack", "urllib3", "asyncio"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

logger = logging.getLogger("cluster_analysis")


async def main():
    from app.services.pipeline_factory import create_pipeline
    from app.config import settings

    pipeline = await create_pipeline()

    logger.info("Running shared stages...")
    t0 = time.monotonic()
    result = await pipeline.run_shared_stages()
    elapsed = time.monotonic() - t0

    if not result:
        print("ERROR: run_shared_stages returned None")
        return

    clusters = result.clusters
    filtered = result.filtered_posts
    total_scanned = result.total_scanned

    # Build a lookup from source_id to post for enrichment
    post_lookup = {}
    for p in filtered:
        sid = p.get("source_id", "")
        if sid:
            post_lookup[sid] = p

    print("\n" + "=" * 80)
    print(f"  DETAILED CLUSTER ANALYSIS — {len(clusters)} clusters entering Stage 3")
    print(f"  Total time: {elapsed:.1f}s | Scanned: {total_scanned} | Filtered: {len(filtered)}")
    print("=" * 80)

    # Analysis metrics
    issues = []
    good = []

    for i, c in enumerate(clusters, 1):
        posts = c.posts
        platforms = {}
        opp_scores = []
        for p in posts:
            plat = p.get("source", "?")
            platforms[plat] = platforms.get(plat, 0) + 1
            opp_scores.append(p.get("opportunity_score", 0))

        avg_opp = sum(opp_scores) / len(opp_scores) if opp_scores else 0
        plat_str = ", ".join(f"{k}:{v}" for k, v in sorted(platforms.items(), key=lambda x: -x[1]))

        print(f"\n{'─' * 80}")
        print(f"  Cluster {i}/{len(clusters)}: {c.title}")
        print(f"  Signal: {c.signal_score:.1f} | Posts: {len(posts)} | Avg opp_score: {avg_opp:.1f} | Platforms: {plat_str}")
        print(f"{'─' * 80}")

        for j, p in enumerate(posts, 1):
            title = p.get("title", "?")[:70]
            source = p.get("source", "?")
            community = p.get("community", "")
            score = p.get("score", 0) or 0
            comments = p.get("num_comments", 0) or 0
            opp = p.get("opportunity_score", 0)
            pain = p.get("pain_type", "")
            keywords = p.get("filter_keywords", [])

            print(f"  {j:>2}. [{opp}] {title}")
            print(f"      {source}/{community} | {score} ups, {comments} comments | {pain} | kw: {keywords}")

            # Show first 150 chars of content for context
            content = p.get("content", "")[:150].replace("\n", " ").strip()
            if content:
                print(f"      > {content}...")

        # Quality checks
        # 1. Are posts actually related?
        all_keywords = []
        for p in posts:
            all_keywords.extend(p.get("filter_keywords", []))

        # 2. Cross-platform signal (stronger if multiple platforms)
        unique_platforms = len(platforms)

        # 3. Low avg opportunity score
        if avg_opp < 2.0:
            issues.append(f"Cluster {i}: Low avg opp_score ({avg_opp:.1f}) — '{c.title[:50]}'")

        if unique_platforms >= 3:
            good.append(f"Cluster {i}: Cross-platform ({unique_platforms} platforms) — '{c.title[:50]}'")

        if len(posts) >= 10:
            good.append(f"Cluster {i}: Strong signal ({len(posts)} posts) — '{c.title[:50]}'")

    # Summary
    print(f"\n{'=' * 80}")
    print("  QUALITY SUMMARY")
    print(f"{'=' * 80}")

    if good:
        print("\n  Strengths:")
        for g in good:
            print(f"    + {g}")

    if issues:
        print("\n  Concerns:")
        for issue in issues:
            print(f"    ! {issue}")

    # Score distribution across all clusters
    all_opp = []
    post_counts = []
    for c in clusters:
        post_counts.append(len(c.posts))
        for p in c.posts:
            all_opp.append(p.get("opportunity_score", 0))

    print(f"\n  Post count distribution: min={min(post_counts)}, max={max(post_counts)}, avg={sum(post_counts)/len(post_counts):.1f}")
    print(f"  Opp score distribution: {dict(sorted({s: all_opp.count(s) for s in set(all_opp)}.items()))}")
    print(f"  Signal score range: {clusters[0].signal_score:.1f} — {clusters[-1].signal_score:.1f}")

    print("\n" + "=" * 80)

    await pipeline.source_repo.session.close()


if __name__ == "__main__":
    asyncio.run(main())
