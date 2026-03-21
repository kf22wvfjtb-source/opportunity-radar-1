"""
Test cluster gate optimization — runs Stage 0-2 only via run_shared_stages.

Compares against the evaluation report baseline:
- Stage 0: 2,412 posts collected
- Stage 1: 310 passed (13.2%)
- Stage 2: 277 clusters (92.4% single-post), 254 after review
- No cluster gate (all 254 entered Stage 3)
"""
import asyncio
import logging
import sys
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
for noisy in ("httpx", "httpcore", "hpack", "urllib3", "asyncio"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

logger = logging.getLogger("cluster_gate_test")


async def main():
    from app.services.pipeline_factory import create_pipeline
    from app.config import settings

    pipeline = await create_pipeline()

    # ── Run shared stages (Stage 0 + 1 + 2 + gate) ──
    logger.info("Running shared stages (collection → filter → cluster → gate)...")
    t0 = time.monotonic()

    result = await pipeline.run_shared_stages()

    t_total = time.monotonic() - t0

    if not result:
        print("ERROR: run_shared_stages returned None (no sources?)")
        return

    clusters = result.clusters
    filtered = result.filtered_posts
    total_scanned = result.total_scanned
    source_breakdown = result.source_breakdown

    total_clusters = len(clusters)
    multi = sum(1 for c in clusters if len(c.posts) > 1)
    single = total_clusters - multi
    single_pct = single / total_clusters * 100 if total_clusters else 0

    # Opportunity score distribution from filtered posts
    score_dist: dict[int, int] = {}
    for p in filtered:
        s = p.get("opportunity_score", 0)
        score_dist[s] = score_dist.get(s, 0) + 1

    # ── Report ──
    print("\n" + "=" * 70)
    print("  CLUSTER GATE OPTIMIZATION — TEST RESULTS")
    print("=" * 70)

    print(f"\n  Total time: {t_total:.1f}s ({t_total/60:.1f} min)")
    print(f"  max_analysis_clusters: {settings.max_analysis_clusters}")

    print("\n--- Stage 0: Collection ---")
    print(f"  Posts collected:     {total_scanned}")
    if source_breakdown:
        for plat, count in sorted(source_breakdown.items(), key=lambda x: -x[1]):
            print(f"    {plat:<20} {count:>5}")

    print("\n--- Stage 1: Filter ---")
    pass_rate = len(filtered) / total_scanned * 100 if total_scanned else 0
    print(f"  Input:               {total_scanned}")
    print(f"  Passed:              {len(filtered)} ({pass_rate:.1f}%)")
    print(f"  Opportunity scores:  {dict(sorted(score_dist.items()))}")

    print("\n--- Stage 2: Cluster + Gate ---")
    print(f"  Clusters (pre-gate): (see logs above for pre-gate count)")
    print(f"  Clusters (post-gate):{total_clusters}")
    print(f"  Multi-post:          {multi} ({100-single_pct:.1f}%)")
    print(f"  Single-post:         {single} ({single_pct:.1f}%)")

    if clusters:
        print(f"  Top signal_score:    {clusters[0].signal_score:.1f}")
        print(f"  Bottom signal_score: {clusters[-1].signal_score:.1f}")

    print(f"\n--- Top 15 Clusters (entering Stage 3) ---")
    for i, c in enumerate(clusters[:15], 1):
        print(f"  {i:>2}. [{c.signal_score:>5.1f}] {c.title[:55]} ({len(c.posts)} posts)")

    print("\n--- Comparison with Baseline (eval report) ---")
    print(f"  {'Metric':<25} {'Baseline':>12} {'Now':>12}")
    print(f"  {'─'*25} {'─'*12} {'─'*12}")
    print(f"  {'Posts collected':<25} {'2,412':>12} {total_scanned:>12,}")
    print(f"  {'Posts filtered':<25} {'310':>12} {len(filtered):>12,}")
    print(f"  {'Pass rate':<25} {'13.2%':>12} {pass_rate:>11.1f}%")
    print(f"  {'Clusters (total)':<25} {'277':>12} {'(see logs)':>12}")
    print(f"  {'Single-post %':<25} {'92.4%':>12} {single_pct:>11.1f}%")
    print(f"  {'→ Stage 3 input':<25} {'254':>12} {total_clusters:>12}")

    print("\n" + "=" * 70)

    await pipeline.source_repo.session.close()


if __name__ == "__main__":
    asyncio.run(main())
