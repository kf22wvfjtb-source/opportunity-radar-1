"""Live integration test: verify HN collector business logic with real data.

Calls collector.collect() directly (same code path as pipeline),
then reports funnel stats, cross-source dedup, and sample posts.

Usage:
    cd backend && source .venv/bin/activate
    python scripts/test_hn_live.py
"""
import asyncio
import time
from datetime import datetime, timezone

from app.collectors.hn_collector import HNCollector
from app.collectors.keyword_filter import KeywordFilter

# ── Same filter as pipeline_factory ──────────────────────────────────────

en_filter = KeywordFilter(
    positive=[
        "frustrated", "hate", "annoying", "wish there was", "can't believe",
        "spent hours", "pain point", "struggle", "looking for", "is there a tool",
        "any recommendations", "I need", "does anyone know", "alternative to",
        "would pay for", "shut up and take my money", "someone should build",
        "business idea", "tired of", "fed up", "broken", "terrible",
        "why is there no", "impossible to", "waste of time",
    ],
    negative=[
        "hiring", "job posting", "salary", "interview", "resume",
        "looking for work", "job hunt",
    ],
)

# ── Seed configs (flattened, same as pipeline passes) ────────────────────

HN_SOURCES = [
    {"identifier": "askstories", "name": "HN Ask Stories",
     "hot_limit": 80, "min_score": 3, "max_age_hours": 48},
    {"identifier": "showstories", "name": "HN Show Stories",
     "hot_limit": 30, "min_score": 5, "max_age_hours": 48},
    {"identifier": "topstories", "name": "HN Top Stories",
     "hot_limit": 30, "min_score": 50, "max_age_hours": 24},
    {"identifier": "search:pain_points", "name": "HN Pain Points (Algolia)",
     "hot_limit": 50, "algolia_min_points": 5, "algolia_max_age_hours": 24, "comment_limit": 5,
     "search_queries": ["pain point", "tired of", "hate using", "why is there no",
                        "impossible to", "better way to"]},
    {"identifier": "search:tool_requests", "name": "HN Tool Requests (Algolia)",
     "hot_limit": 30, "algolia_min_points": 3, "algolia_max_age_hours": 24, "comment_limit": 5,
     "search_queries": ["looking for a tool", "alternative to", "need a tool",
                        "best tool for", "open source alternative", "anyone built"]},
    {"identifier": "search:willingness_to_pay", "name": "HN Pay Signals (Algolia)",
     "hot_limit": 20, "algolia_min_points": 3, "algolia_max_age_hours": 48, "comment_limit": 5,
     "search_queries": ["would pay for", "willing to pay", "business idea"]},
]


def age_str(ts: float) -> str:
    h = (time.time() - ts) / 3600
    return f"{int(h * 60)}m" if h < 1 else (f"{h:.0f}h" if h < 24 else f"{h / 24:.1f}d")


async def main():
    # Single collector instance (same as pipeline) — _seen_ids shared across sources
    collector = HNCollector(keyword_filter=en_filter)

    grand_total = 0

    print(f"\n{'=' * 90}")
    print(f"  HN Collector — Live Integration Test")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print(f"  Single collector instance — cross-source dedup via _seen_ids")
    print(f"{'=' * 90}")

    for source in HN_SOURCES:
        name = source["name"]
        ident = source["identifier"]
        is_algolia = ident.startswith("search:")

        print(f"\n{'─' * 90}")
        print(f"  {name}  |  mode={'Algolia' if is_algolia else 'Firebase'}  |  {ident}")
        print(f"{'─' * 90}")

        seen_before = len(collector._seen_ids)

        t0 = time.monotonic()
        try:
            posts = await collector.collect(source)
        except Exception as e:
            print(f"  ERROR: {e}")
            continue
        elapsed = time.monotonic() - t0

        seen_after = len(collector._seen_ids)
        new_ids_added = seen_after - seen_before

        print(f"  Results:       {len(posts)} posts  |  Time: {elapsed:.1f}s")
        print(f"  Dedup:         {new_ids_added} new IDs added to _seen_ids (total: {seen_after})")
        if new_ids_added > len(posts):
            # This shouldn't happen but check anyway
            print(f"  WARNING: more IDs added ({new_ids_added}) than posts ({len(posts)})")

        grand_total += len(posts)

        if not posts:
            print("  (no posts returned)")
            continue

        # Stats
        scores = [p.score for p in posts]
        with_comments = sum(1 for p in posts if p.top_comments)
        print(f"  Score range:   {min(scores)} – {max(scores)}  (median {sorted(scores)[len(scores)//2]})")
        print(f"  With comments: {with_comments}/{len(posts)}")

        # Sample posts
        print(f"\n  Sample posts:")
        for i, p in enumerate(posts[:6]):
            title = p.title[:65] + "..." if len(p.title) > 65 else p.title
            cmts = f"  [{len(p.top_comments)} cmts]" if p.top_comments else ""
            print(f"    {i+1}. ↑{p.score:<4} {age_str(p.posted_at):>5}  {title}{cmts}")
        if len(posts) > 6:
            print(f"    ... +{len(posts) - 6} more")

    # ── Grand summary ──
    print(f"\n{'=' * 90}")
    print(f"  SUMMARY")
    print(f"{'=' * 90}")
    print(f"  Total posts (all deduplicated):  {grand_total}")
    print(f"  Total unique story IDs tracked:  {len(collector._seen_ids)}")
    print(f"  Sources tested:  {len(HN_SOURCES)} "
          f"({sum(1 for s in HN_SOURCES if not s['identifier'].startswith('search:'))} Firebase"
          f" + {sum(1 for s in HN_SOURCES if s['identifier'].startswith('search:'))} Algolia)")
    print(f"{'=' * 90}\n")


if __name__ == "__main__":
    asyncio.run(main())
