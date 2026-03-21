"""
Collection-only test: runs all collectors against active sources and reports
quantity + quality metrics per platform. No LLM stages, no DB writes.

Usage:
    cd backend && python -m scripts.test_collection
"""
import asyncio
import logging
import sys
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("collection_test")

# Suppress noisy HTTP logs
for name in ("httpx", "httpcore", "hpack", "urllib3"):
    logging.getLogger(name).setLevel(logging.WARNING)


@dataclass
class SourceResult:
    platform: str
    identifier: str
    name: str
    tier: int
    post_count: int
    duration_ms: int
    error: str | None = None


async def main():
    from app.models.database import async_session
    from app.repos.source_repo import SourceRepo
    from app.services.pipeline_factory import create_collectors

    collectors = create_collectors()
    logger.info(f"Created {len(collectors)} collectors: {list(collectors.keys())}")

    async with async_session() as session:
        source_repo = SourceRepo(session)
        sources = await source_repo.list_all_active_sources()

    logger.info(f"Found {len(sources)} active sources (deduped)")

    # Group sources by platform
    by_platform: dict[str, list] = defaultdict(list)
    for s in sources:
        by_platform[s.platform].append(s)

    print(f"\n{'='*70}")
    print(f"  Source Distribution")
    print(f"{'='*70}")
    for platform in sorted(by_platform, key=lambda p: -len(by_platform[p])):
        srcs = by_platform[platform]
        has_collector = platform in collectors
        status = "OK" if has_collector else "NO COLLECTOR"
        print(f"  {platform:<18} {len(srcs):>3} sources  [{status}]")
    print(f"  {'TOTAL':<18} {len(sources):>3} sources")

    # Run all collectors concurrently
    results: list[SourceResult] = []
    all_posts = []
    sem = asyncio.Semaphore(10)  # limit concurrency

    async def collect_one(source) -> SourceResult:
        platform = source.platform
        collector = collectors.get(platform)
        if not collector:
            return SourceResult(
                platform=platform, identifier=source.identifier,
                name=source.name, tier=source.tier,
                post_count=0, duration_ms=0, error="no collector",
            )

        config = {
            "identifier": source.identifier,
            "hot_limit": (source.config or {}).get("hot_limit", 50),
            "new_limit": (source.config or {}).get("new_limit", 30),
        }
        if source.config:
            for k, v in source.config.items():
                if k not in config:
                    config[k] = v

        async with sem:
            t0 = time.monotonic()
            try:
                posts = await collector.collect(config)
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                all_posts.extend(posts)
                return SourceResult(
                    platform=platform, identifier=source.identifier,
                    name=source.name, tier=source.tier,
                    post_count=len(posts), duration_ms=elapsed_ms,
                )
            except Exception as e:
                elapsed_ms = int((time.monotonic() - t0) * 1000)
                logger.error(f"FAILED {platform}/{source.identifier}: {e}")
                return SourceResult(
                    platform=platform, identifier=source.identifier,
                    name=source.name, tier=source.tier,
                    post_count=0, duration_ms=elapsed_ms,
                    error=str(e)[:200],
                )

    print(f"\n{'='*70}")
    print(f"  Running collection...")
    print(f"{'='*70}\n")

    t_start = time.monotonic()
    tasks = [collect_one(s) for s in sources]
    results = await asyncio.gather(*tasks)
    total_elapsed = time.monotonic() - t_start

    # ── Per-source detail ──
    print(f"\n{'='*70}")
    print(f"  Per-Source Results")
    print(f"{'='*70}")
    print(f"  {'Platform':<15} {'Source':<35} {'Posts':>6} {'Time':>8} {'Status'}")
    print(f"  {'-'*15} {'-'*35} {'-'*6} {'-'*8} {'-'*20}")

    for r in sorted(results, key=lambda x: (x.platform, -x.post_count)):
        status = f"ERR: {r.error[:40]}" if r.error else "OK"
        ident = r.identifier[:33] if len(r.identifier) > 35 else r.identifier
        print(f"  {r.platform:<15} {ident:<35} {r.post_count:>6} {r.duration_ms:>6}ms  {status}")

    # ── Per-platform aggregation ──
    platform_stats: dict[str, dict] = defaultdict(lambda: {
        "sources": 0, "posts": 0, "errors": 0, "total_ms": 0,
    })
    for r in results:
        ps = platform_stats[r.platform]
        ps["sources"] += 1
        ps["posts"] += r.post_count
        ps["total_ms"] += r.duration_ms
        if r.error:
            ps["errors"] += 1

    print(f"\n{'='*70}")
    print(f"  Platform Summary")
    print(f"{'='*70}")
    print(f"  {'Platform':<18} {'Sources':>7} {'Posts':>7} {'Errors':>7} {'Avg ms':>8} {'Total ms':>10}")
    print(f"  {'-'*18} {'-'*7} {'-'*7} {'-'*7} {'-'*8} {'-'*10}")

    total_posts = 0
    total_errors = 0
    for platform in sorted(platform_stats, key=lambda p: -platform_stats[p]["posts"]):
        ps = platform_stats[platform]
        avg_ms = ps["total_ms"] // max(ps["sources"], 1)
        print(f"  {platform:<18} {ps['sources']:>7} {ps['posts']:>7} {ps['errors']:>7} {avg_ms:>8} {ps['total_ms']:>10}")
        total_posts += ps["posts"]
        total_errors += ps["errors"]

    print(f"  {'-'*18} {'-'*7} {'-'*7} {'-'*7}")
    print(f"  {'TOTAL':<18} {len(results):>7} {total_posts:>7} {total_errors:>7}")

    # ── Quality metrics ──
    print(f"\n{'='*70}")
    print(f"  Quality Metrics")
    print(f"{'='*70}")

    if all_posts:
        has_title = sum(1 for p in all_posts if p.title and len(p.title.strip()) > 5)
        has_content = sum(1 for p in all_posts if p.content and len(p.content.strip()) > 20)
        has_comments = sum(1 for p in all_posts if p.top_comments and len(p.top_comments) > 0)
        has_url = sum(1 for p in all_posts if p.url and p.url.startswith("http"))
        has_score = sum(1 for p in all_posts if p.score and p.score > 0)
        has_author = sum(1 for p in all_posts if p.author and p.author.strip())

        n = len(all_posts)
        print(f"  Total posts:       {n}")
        print(f"  Has title (>5ch):  {has_title:>6} ({has_title*100//n}%)")
        print(f"  Has content(>20):  {has_content:>6} ({has_content*100//n}%)")
        print(f"  Has comments:      {has_comments:>6} ({has_comments*100//n}%)")
        print(f"  Has URL:           {has_url:>6} ({has_url*100//n}%)")
        print(f"  Has score > 0:     {has_score:>6} ({has_score*100//n}%)")
        print(f"  Has author:        {has_author:>6} ({has_author*100//n}%)")

        # Dedup check
        source_ids = [p.source_id for p in all_posts]
        unique_ids = set(source_ids)
        dup_count = len(source_ids) - len(unique_ids)
        print(f"\n  Unique source_ids: {len(unique_ids)}")
        print(f"  Duplicates:        {dup_count}")

        # Language distribution
        lang_counts: dict[str, int] = defaultdict(int)
        for p in all_posts:
            lang_counts[p.language] += 1
        print(f"\n  Language distribution:")
        for lang, count in sorted(lang_counts.items(), key=lambda x: -x[1]):
            print(f"    {lang}: {count} ({count*100//n}%)")

        # Content length stats per platform
        print(f"\n  Content length (chars) per platform:")
        platform_content_lens: dict[str, list[int]] = defaultdict(list)
        for p in all_posts:
            platform_content_lens[p.source].append(len(p.content) if p.content else 0)
        for plat in sorted(platform_content_lens, key=lambda p: -len(platform_content_lens[p])):
            lens = platform_content_lens[plat]
            avg_len = sum(lens) // max(len(lens), 1)
            max_len = max(lens)
            min_len = min(lens)
            empty = sum(1 for l in lens if l == 0)
            print(f"    {plat:<15} avg={avg_len:>5}  min={min_len:>4}  max={max_len:>6}  empty={empty}")

        # Sample posts (first 3 per platform)
        print(f"\n{'='*70}")
        print(f"  Sample Posts (top 3 per platform by score)")
        print(f"{'='*70}")
        posts_by_platform: dict[str, list] = defaultdict(list)
        for p in all_posts:
            posts_by_platform[p.source].append(p)
        for plat in sorted(posts_by_platform):
            sorted_posts = sorted(posts_by_platform[plat], key=lambda p: -(p.score or 0))[:3]
            print(f"\n  [{plat}]")
            for p in sorted_posts:
                title = (p.title[:70] + "...") if len(p.title) > 70 else p.title
                content_preview = ""
                if p.content:
                    content_preview = p.content[:80].replace("\n", " ").strip()
                    if len(p.content) > 80:
                        content_preview += "..."
                comments_count = len(p.top_comments) if p.top_comments else 0
                print(f"    score={p.score:<5} comments={comments_count:<3} | {title}")
                if content_preview:
                    print(f"      content: {content_preview}")
    else:
        print(f"  No posts collected!")

    # ── Final summary ──
    print(f"\n{'='*70}")
    print(f"  Final Summary")
    print(f"{'='*70}")
    print(f"  Time:        {datetime.now(timezone.utc).isoformat()}")
    print(f"  Duration:    {total_elapsed:.1f}s ({total_elapsed/60:.1f} min)")
    print(f"  Sources:     {len(results)} total, {len(results) - total_errors} succeeded, {total_errors} failed")
    print(f"  Posts:        {total_posts} total, {len(set(p.source_id for p in all_posts))} unique")
    failed_sources = [r for r in results if r.error]
    zero_sources = [r for r in results if not r.error and r.post_count == 0]
    if failed_sources:
        print(f"\n  Failed sources ({len(failed_sources)}):")
        for r in failed_sources:
            print(f"    {r.platform}/{r.identifier}: {r.error}")
    if zero_sources:
        print(f"\n  Zero-yield sources ({len(zero_sources)}):")
        for r in zero_sources:
            print(f"    {r.platform}/{r.identifier}")
    print(f"{'='*70}\n")


if __name__ == "__main__":
    asyncio.run(main())
