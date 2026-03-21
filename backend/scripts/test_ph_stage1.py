"""Live test: Collect PH Today → run through Stage 1 filter → show results.

Run from backend/: python scripts/test_ph_stage1.py
"""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from app.config import settings
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.producthunt_collector import ProductHuntCollector
from app.analyzers.stage1_filter import RoughFilter
from app.llm import get_llm_provider

EN_POSITIVE = [
    "frustrated", "painful", "wish there was", "looking for",
    "alternative to", "struggling with", "need a tool",
    "how do you handle", "is there a way", "any recommendations",
]
EN_NEGATIVE = ["hiring", "job posting", "salary", "interview", "resume"]


async def main():
    if not settings.producthunt_token:
        print("PRODUCTHUNT_TOKEN not set")
        sys.exit(1)

    # --- Step 1: Collect from PH Today ---
    print("=" * 80)
    print("  Step 1: Collecting from PH Today")
    print("=" * 80)

    collector = ProductHuntCollector(
        token=settings.producthunt_token,
        keyword_filter=KeywordFilter(positive=EN_POSITIVE, negative=EN_NEGATIVE),
    )

    posts = await collector.collect({
        "identifier": "today",
        "hot_limit": 20,
        "min_votes": 5,
    })

    print(f"\n  Collected {len(posts)} posts\n")

    # Show a few examples of the new content format
    print("-" * 80)
    print("  Sample content (first 3 posts):")
    print("-" * 80)
    for i, p in enumerate(posts[:3]):
        print(f"\n  [{i+1}] Title: {p.title}")
        print(f"      Score: {p.score} | Comments: {p.num_comments}")
        print(f"      Content:")
        for line in p.content.split("\n"):
            print(f"        {line}")
        if p.top_comments:
            print(f"      Top comment: {p.top_comments[0]['body'][:120]}...")
        print()

    if not posts:
        print("No posts collected, exiting.")
        return

    # --- Step 2: Run through Stage 1 ---
    print("=" * 80)
    print("  Step 2: Running Stage 1 filter")
    print("=" * 80)

    llm = get_llm_provider()
    stage1 = RoughFilter(llm)

    # Build raw_posts dicts as pipeline expects
    raw_posts = []
    for p in posts:
        comments_str = "\n".join(
            f"  - {c['body'][:200]}" for c in (p.top_comments or [])[:5]
        )
        raw_posts.append({
            "source_id": p.source_id,
            "platform": p.source,
            "community": p.community,
            "title": p.title,
            "content": p.content,
            "score": p.score,
            "num_comments": p.num_comments,
            "comments": comments_str or "(no comments)",
        })

    # filter_batch returns only PASSED posts (as dicts with added fields)
    passed_ids = set()
    passed_posts = await stage1.filter_batch(raw_posts)
    for p in passed_posts:
        passed_ids.add(p["source_id"])

    rejected_posts = [p for p in posts if p.source_id not in passed_ids]

    print(f"\n  Results: {len(passed_posts)} PASSED / {len(rejected_posts)} REJECTED out of {len(posts)}")
    print(f"  Pass rate: {len(passed_posts)/len(posts)*100:.0f}%\n")

    # Show passed posts
    print("-" * 80)
    print(f"  PASSED ({len(passed_posts)}):")
    print("-" * 80)
    for r in passed_posts:
        post = next((p for p in posts if p.source_id == r["source_id"]), None)
        if not post:
            continue
        print(f"\n  [{r.get('pain_type','')}] opp_score={r.get('opportunity_score',0)}  {post.title[:70]}")
        print(f"    upvotes={post.score}  keywords={r.get('filter_keywords',[])}")
        # Show "What it solves" line
        for line in post.content.split("\n"):
            if line.startswith("What it solves:"):
                print(f"    {line[:140]}")
                break

    # Show rejected posts
    print(f"\n{'-' * 80}")
    print(f"  REJECTED ({len(rejected_posts)}):")
    print("-" * 80)
    for p in rejected_posts:
        print(f"  x  {p.title[:70]}  (upvotes={p.score})")

    # Pain type distribution
    from collections import Counter
    type_dist = Counter(r.get("pain_type", "") for r in passed_posts)
    print(f"\n{'-' * 80}")
    print(f"  Pain type distribution (passed only):")
    print("-" * 80)
    for pt, cnt in type_dist.most_common():
        print(f"    {pt:<25} {cnt}")


if __name__ == "__main__":
    asyncio.run(main())
