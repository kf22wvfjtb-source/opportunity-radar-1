"""Live integration test: verify Dev.to collector data quality.

Calls collector.collect() directly (same code path as pipeline),
then reports funnel stats, engagement distribution, and sample posts.

Usage:
    cd backend && source .venv/bin/activate
    python scripts/test_devto_live.py
"""
import asyncio
import time
from datetime import datetime, timezone

from app.collectors.devto_collector import DevToCollector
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

# ── Seed configs (matches seed.py) ───────────────────────────────────────

DEVTO_SOURCES = [
    # Retained — core discussion sources
    {"identifier": "discuss_daily", "name": "Dev.to Discuss Daily", "hot_limit": 60, "min_reactions": 1},
    {"identifier": "tag:help", "name": "Dev.to Tag Help", "hot_limit": 60, "top": 3, "min_reactions": 1},
    {"identifier": "showdev", "name": "Dev.to Show Dev", "hot_limit": 60, "min_reactions": 1},
    # High value — startup/indie/SaaS/opensource
    {"identifier": "tag:startup", "name": "Dev.to Startup", "hot_limit": 50, "min_reactions": 1},
    {"identifier": "tag:buildinpublic", "name": "Dev.to Build In Public", "hot_limit": 50, "min_reactions": 1},
    {"identifier": "tag:saas", "name": "Dev.to SaaS", "hot_limit": 40, "top": 3, "min_reactions": 1},
    {"identifier": "tag:opensource", "name": "Dev.to Open Source", "hot_limit": 50, "min_reactions": 1},
    # Medium value — devtools/architecture/cli/performance
    {"identifier": "tag:devtools", "name": "Dev.to DevTools", "hot_limit": 40, "top": 3, "min_reactions": 1},
    {"identifier": "tag:architecture", "name": "Dev.to Architecture", "hot_limit": 50, "min_reactions": 1},
    {"identifier": "tag:cli", "name": "Dev.to CLI", "hot_limit": 30, "top": 3, "min_reactions": 1},
    {"identifier": "tag:performance", "name": "Dev.to Performance", "hot_limit": 40, "top": 3, "min_reactions": 1},
]


def age_str(ts: float) -> str:
    h = (time.time() - ts) / 3600
    return f"{int(h * 60)}m" if h < 1 else (f"{h:.0f}h" if h < 24 else f"{h / 24:.1f}d")


async def main():
    collector = DevToCollector(keyword_filter=en_filter)

    print(f"\n{'=' * 90}")
    print(f"  Dev.to Collector — Live Test (optimized: engagement filter + body fetch)")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print(f"  11 sources, min_reactions=1, body fetch enabled")
    print(f"{'=' * 90}")

    grand_total = 0
    all_posts = []

    for source in DEVTO_SOURCES:
        name = source["name"]
        ident = source["identifier"]

        print(f"\n{'─' * 90}")
        print(f"  {name}  |  identifier={ident}  |  limit={source['hot_limit']}")
        print(f"{'─' * 90}")

        t0 = time.monotonic()
        try:
            posts = await collector.collect(source)
        except Exception as e:
            print(f"  ERROR: {e}")
            continue
        elapsed = time.monotonic() - t0

        grand_total += len(posts)
        all_posts.extend(posts)

        print(f"  Results:       {len(posts)} posts  |  Time: {elapsed:.1f}s")

        if not posts:
            print("  (no posts returned)")
            continue

        # Engagement distribution
        scores = [p.score for p in posts]
        comments = [p.num_comments for p in posts]
        zero_engagement = sum(1 for p in posts if p.score == 0 and p.num_comments == 0)
        high_engagement = sum(1 for p in posts if p.score >= 10 or p.num_comments >= 5)

        print(f"  Reactions:     min={min(scores)}, max={max(scores)}, "
              f"median={sorted(scores)[len(scores)//2]}")
        print(f"  Comments:      min={min(comments)}, max={max(comments)}, "
              f"median={sorted(comments)[len(comments)//2]}")
        print(f"  Engagement:    zero={zero_engagement}, high(>=10r/>=5c)={high_engagement}")

        with_comments_fetched = sum(1 for p in posts if p.top_comments)
        print(f"  Comments fetched: {with_comments_fetched}/{len(posts)}")

        # Content length distribution
        content_lens = [len(p.content) for p in posts]
        with_body = sum(1 for cl in content_lens if cl > 200)
        print(f"  Content:       avg={sum(content_lens)//len(content_lens)} chars, "
              f"with body(>200)={with_body}/{len(posts)} ({with_body*100//len(posts)}%)")

        # Sample posts (sorted by engagement)
        sorted_posts = sorted(posts, key=lambda p: p.score + p.num_comments * 2, reverse=True)
        print(f"\n  Top engaged posts:")
        for i, p in enumerate(sorted_posts[:5]):
            title = p.title[:55] + "..." if len(p.title) > 55 else p.title
            cmts = f"  [{len(p.top_comments)} cmts]" if p.top_comments else ""
            content_len = len(p.content)
            print(f"    {i+1}. ↑{p.score:<4} 💬{p.num_comments:<3} {age_str(p.posted_at):>5}  "
                  f"{title}  ({content_len}ch){cmts}")

        await asyncio.sleep(1.0)  # Rate limit between sources

    # ── Grand summary ──
    print(f"\n{'=' * 90}")
    print(f"  SUMMARY")
    print(f"{'=' * 90}")
    print(f"  Total posts collected:     {grand_total}")

    if all_posts:
        zero_total = sum(1 for p in all_posts if p.score == 0 and p.num_comments == 0)
        high_total = sum(1 for p in all_posts if p.score >= 10 or p.num_comments >= 5)
        with_body = sum(1 for p in all_posts if len(p.content) > 200)
        content_lens = [len(p.content) for p in all_posts]
        avg_content = sum(content_lens) // len(content_lens)

        print(f"  Zero engagement:           {zero_total} ({zero_total*100//max(grand_total,1)}%)")
        print(f"  High engagement:           {high_total} ({high_total*100//max(grand_total,1)}%)")
        print(f"  With body (>200 chars):    {with_body} ({with_body*100//max(grand_total,1)}%)")
        print(f"  Avg content length:        {avg_content} chars")

        # Acceptance criteria check
        print(f"\n  ── Acceptance Criteria ──")
        ze_pct = zero_total * 100 // max(grand_total, 1)
        body_pct = with_body * 100 // max(grand_total, 1)
        print(f"  [{'✓' if ze_pct < 5 else '✗'}] Zero engagement < 5%:    {ze_pct}%")
        print(f"  [{'✓' if body_pct > 80 else '✗'}] Body content > 80%:     {body_pct}%")
        print(f"  [{'✓' if grand_total >= 100 else '✗'}] Total >= 100 posts:     {grand_total}")
    print(f"{'=' * 90}\n")


if __name__ == "__main__":
    asyncio.run(main())
