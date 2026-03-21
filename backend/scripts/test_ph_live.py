"""Live test: Product Hunt collector — all sources from seed.

Run from backend/: python scripts/test_ph_live.py
"""

import asyncio
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from app.config import settings
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.producthunt_collector import ProductHuntCollector
from app.services.seed import PH_SOURCES

EN_POSITIVE = [
    "frustrated", "painful", "wish there was", "looking for",
    "alternative to", "struggling with", "need a tool",
    "how do you handle", "is there a way", "any recommendations",
]
EN_NEGATIVE = ["hiring", "job posting", "salary", "interview", "resume"]

en_filter = KeywordFilter(positive=EN_POSITIVE, negative=EN_NEGATIVE)


def format_age(ts: float) -> str:
    delta = datetime.now(timezone.utc) - datetime.fromtimestamp(ts, tz=timezone.utc)
    hours = delta.total_seconds() / 3600
    if hours < 24:
        return f"{hours:.0f}h ago"
    return f"{delta.days}d ago"


async def test_source(collector, name: str, config: dict):
    print(f"\n{'='*80}")
    print(f"  {name}  |  identifier: {config['identifier']}")
    print(f"{'='*80}")

    posts = await collector.collect(config)

    if not posts:
        print("  ⚠️  No posts collected!")
        return []

    scores = [p.score for p in posts]
    comment_counts = [p.num_comments for p in posts]
    content_lens = [len(p.content) for p in posts]
    total_comments = sum(len(p.top_comments) for p in posts)
    ages_h = [(datetime.now(timezone.utc) - datetime.fromtimestamp(p.posted_at, tz=timezone.utc)).total_seconds() / 3600 for p in posts]

    print(f"\n  📊 Stats:")
    print(f"     Posts:          {len(posts)}")
    print(f"     Votes:          {min(scores)} ~ {max(scores)}  (avg {sum(scores)/len(scores):.0f})")
    print(f"     Comments:       {min(comment_counts)} ~ {max(comment_counts)}  (scraped bodies: {total_comments})")
    print(f"     Content len:    {min(content_lens)} ~ {max(content_lens)} chars  (avg {sum(content_lens)/len(content_lens):.0f})")
    print(f"     Age:            {format_age(posts[0].posted_at)} ~ {format_age(posts[-1].posted_at)}")

    # Quality checks
    empty_content = sum(1 for p in posts if len(p.content) < 20)
    no_comments = sum(1 for p in posts if not p.top_comments)
    no_desc = sum(1 for p in posts if "What it solves:" not in p.content)
    html_leak = sum(1 for p in posts for c in p.top_comments if "<p>" in c["body"] or "<br>" in c["body"])

    issues = []
    if empty_content: issues.append(f"short content: {empty_content}")
    if no_comments: issues.append(f"no comments: {no_comments}")
    if no_desc: issues.append(f"no description: {no_desc}")
    if html_leak: issues.append(f"HTML in comments: {html_leak}")
    print(f"     Quality:        {'✅ all good' if not issues else '⚠️  ' + ', '.join(issues)}")

    # Top 3 posts
    print(f"\n  📝 Top 3:")
    for i, p in enumerate(posts[:3]):
        print(f"     [{i+1}] {p.title[:70]}")
        print(f"         ⬆️ {p.score}  💬 {p.num_comments}  🕐 {format_age(p.posted_at)}  📁 {p.community}")
        if p.top_comments:
            c = p.top_comments[0]["body"][:100]
            print(f"         💬 \"{c}{'...' if len(p.top_comments[0]['body']) > 100 else ''}\"")

    return posts


async def main():
    if not settings.producthunt_token:
        print("❌ PRODUCTHUNT_TOKEN not set in .env")
        sys.exit(1)

    print(f"🚀 Product Hunt — Full Source Test ({len(PH_SOURCES)} sources)")
    print(f"   Token: {settings.producthunt_token[:8]}...{settings.producthunt_token[-4:]}")

    collector = ProductHuntCollector(
        token=settings.producthunt_token,
        keyword_filter=en_filter,
    )

    all_posts = []
    source_stats = []

    for src in PH_SOURCES:
        config = {**src["config"], "identifier": src["identifier"]}
        posts = await test_source(collector, src["name"], config)
        all_posts.extend(posts)
        source_stats.append((src["name"], src["identifier"], len(posts)))
        await asyncio.sleep(0.5)  # be polite to PH API

    # Dedup check
    all_ids = [p.source_id for p in all_posts]
    unique_ids = set(all_ids)
    dupes = len(all_ids) - len(unique_ids)

    # Summary
    print(f"\n{'='*80}")
    print(f"  📋 OVERALL SUMMARY")
    print(f"{'='*80}")
    print(f"\n  Source breakdown:")
    print(f"  {'Source':<25} {'Identifier':<30} {'Posts':>5}")
    print(f"  {'-'*65}")
    for name, ident, count in source_stats:
        print(f"  {name:<25} {ident:<30} {count:>5}")
    print(f"  {'-'*65}")
    print(f"  {'TOTAL':<25} {'':30} {len(all_posts):>5}")
    print(f"  {'Unique (deduped)':<25} {'':30} {len(unique_ids):>5}")
    print(f"  {'Duplicates':<25} {'':30} {dupes:>5}")

    if dupes:
        # Show which sources overlap
        id_sources = {}
        for p in all_posts:
            id_sources.setdefault(p.source_id, []).append(p.community)
        dup_examples = [(sid, srcs) for sid, srcs in id_sources.items() if len(srcs) > 1]
        print(f"\n  ⚠️  Duplicate examples (post appears in multiple topics):")
        for sid, srcs in dup_examples[:5]:
            post = next(p for p in all_posts if p.source_id == sid)
            print(f"     {post.title[:60]}  →  topics: {srcs}")

    # Community distribution
    communities = Counter(p.community for p in all_posts)
    print(f"\n  Community distribution (top 10):")
    for comm, cnt in communities.most_common(10):
        print(f"     {comm:<30} {cnt:>4}")


if __name__ == "__main__":
    asyncio.run(main())
