"""Benchmark: measure actual post counts per platform with real seed configs.

Run:  .venv/bin/python tests/benchmark_collection_volume.py
"""

import asyncio
import sys
import time

sys.path.insert(0, "src")

from app.config import settings
from app.collectors.keyword_filter import KeywordFilter
from app.services.seed import (
    HN_SOURCES, V2EX_SOURCES, JIKE_SOURCES, RSS_SOURCES,
    GITHUB_SOURCES, SO_SOURCES, PH_SOURCES, DEVTO_SOURCES, LOBSTERS_SOURCES,
)

# Permissive filter — measure volume, not relevance
NO_FILTER = KeywordFilter(positive=[], negative=[])


async def bench_platform(name: str, collector, configs: list[dict]) -> int:
    total = 0
    for cfg in configs:
        ident = cfg["identifier"]
        try:
            t0 = time.time()
            results = await collector.collect(cfg)
            dt = time.time() - t0
            n = len(results)
            total += n
            print(f"  {name}/{ident}: {n} posts ({dt:.1f}s)")
        except Exception as e:
            print(f"  {name}/{ident}: ERROR {e}")
    return total


async def main():
    print("=" * 60)
    print("Collection Volume Benchmark")
    print("=" * 60)

    grand_total = 0
    platform_totals = {}

    # ── HN ──
    from app.collectors.hn_collector import HNCollector
    hn = HNCollector(keyword_filter=NO_FILTER)
    hn_configs = [{"identifier": s["identifier"], **s.get("config", {})} for s in HN_SOURCES]
    n = await bench_platform("HN", hn, hn_configs)
    platform_totals["HN"] = n
    grand_total += n

    # ── V2EX ──
    from app.collectors.v2ex_collector import V2EXCollector
    v2ex = V2EXCollector(token=settings.v2ex_token, keyword_filter=NO_FILTER)
    v2ex_configs = [{"identifier": s["identifier"], **s.get("config", {})} for s in V2EX_SOURCES]
    n = await bench_platform("V2EX", v2ex, v2ex_configs)
    platform_totals["V2EX"] = n
    grand_total += n

    # ── Dev.to ──
    from app.collectors.devto_collector import DevToCollector
    devto = DevToCollector(keyword_filter=NO_FILTER)
    devto_configs = [{"identifier": s["identifier"], **s.get("config", {})} for s in DEVTO_SOURCES]
    n = await bench_platform("Dev.to", devto, devto_configs)
    platform_totals["Dev.to"] = n
    grand_total += n

    # ── SO ──
    from app.collectors.stackoverflow_collector import StackOverflowCollector
    so = StackOverflowCollector(api_key=settings.stackoverflow_api_key, keyword_filter=NO_FILTER)
    so_configs = [{"identifier": s["identifier"], **s.get("config", {})} for s in SO_SOURCES]
    n = await bench_platform("SO", so, so_configs)
    platform_totals["SO"] = n
    grand_total += n

    # ── Lobsters ──
    from app.collectors.lobsters_collector import LobstersCollector
    lobsters = LobstersCollector(keyword_filter=NO_FILTER)
    lobsters_configs = [{"identifier": s["identifier"], **s.get("config", {})} for s in LOBSTERS_SOURCES]
    n = await bench_platform("Lobsters", lobsters, lobsters_configs)
    platform_totals["Lobsters"] = n
    grand_total += n

    # ── GitHub ──
    if settings.github_token:
        from app.collectors.github_collector import GitHubCollector
        gh = GitHubCollector(token=settings.github_token, keyword_filter=NO_FILTER)
        gh_configs = [{"identifier": s["identifier"], **s.get("config", {})} for s in GITHUB_SOURCES]
        n = await bench_platform("GitHub", gh, gh_configs)
        platform_totals["GitHub"] = n
        grand_total += n
    else:
        print("  GitHub: SKIPPED (no token)")

    # ── Product Hunt ──
    if settings.producthunt_token:
        from app.collectors.producthunt_collector import ProductHuntCollector
        ph = ProductHuntCollector(token=settings.producthunt_token, keyword_filter=NO_FILTER)
        ph_configs = [{"identifier": s["identifier"], **s.get("config", {})} for s in PH_SOURCES]
        n = await bench_platform("PH", ph, ph_configs)
        platform_totals["PH"] = n
        grand_total += n
    else:
        print("  PH: SKIPPED (no token)")

    # ── Jike ──
    if settings.jike_refresh_token:
        from app.collectors.jike_collector import JikeCollector
        jike = JikeCollector(refresh_token=settings.jike_refresh_token, keyword_filter=NO_FILTER)
        jike_configs = [{"identifier": s["identifier"], **s.get("config", {})} for s in JIKE_SOURCES]
        n = await bench_platform("Jike", jike, jike_configs)
        platform_totals["Jike"] = n
        grand_total += n
    else:
        print("  Jike: SKIPPED (no token)")

    # ── RSS ──
    from app.collectors.rss_collector import RSSCollector
    rss = RSSCollector(rsshub_url=settings.rsshub_url, keyword_filter=NO_FILTER)
    rss_configs = [{"identifier": s["identifier"], **s.get("config", {})} for s in RSS_SOURCES]
    n = await bench_platform("RSS", rss, rss_configs)
    platform_totals["RSS"] = n
    grand_total += n

    # ── Summary ──
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    for platform, count in sorted(platform_totals.items(), key=lambda x: -x[1]):
        print(f"  {platform:12s}  {count:>4d}")
    print(f"  {'TOTAL':12s}  {grand_total:>4d}")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
