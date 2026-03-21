"""V2EX collector end-to-end live test.

Tests all V2EX seed sources against real API, reports filtering stats and sample posts.
Run from backend/: python scripts/test_v2ex_live.py
"""

import asyncio
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from app.config import settings
from app.services.pipeline_factory import DEFAULT_NEGATIVE_KEYWORDS_ZH, DEFAULT_POSITIVE_KEYWORDS_ZH
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.v2ex_collector import V2EXCollector

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

zh_filter = KeywordFilter(
    positive=DEFAULT_POSITIVE_KEYWORDS_ZH,
    negative=DEFAULT_NEGATIVE_KEYWORDS_ZH,
)

# Match seed.py V2EX_SOURCES
SOURCES = [
    ("V2EX 创意",     {"identifier": "create",     "hot_limit": 100}),
    ("V2EX 程序员",   {"identifier": "programmer", "hot_limit": 100}),
    ("V2EX 问与答",   {"identifier": "qna",        "hot_limit": 100}),
    ("V2EX 分享发现", {"identifier": "share",       "hot_limit": 50}),
    ("V2EX macOS",    {"identifier": "macos",       "hot_limit": 50}),
    ("V2EX 云计算",   {"identifier": "cloud",       "hot_limit": 50}),
    ("V2EX 创造者",   {"identifier": "starter",      "hot_limit": 50}),
    ("V2EX 商业模式", {"identifier": "business",     "hot_limit": 50}),
    ("V2EX 创业组队", {"identifier": "meet",          "hot_limit": 50}),
]


def age_str(ts: float) -> str:
    hours = (time.time() - ts) / 3600
    if hours < 1:
        return f"{hours*60:.0f}m ago"
    if hours < 24:
        return f"{hours:.0f}h ago"
    return f"{hours/24:.1f}d ago"


async def test_source(collector: V2EXCollector, name: str, config: dict) -> dict:
    start = time.time()
    try:
        posts = await collector.collect(config)
        elapsed = time.time() - start

        # Stats
        with_content = sum(1 for p in posts if p.content.strip())
        with_comments = sum(1 for p in posts if p.top_comments)
        has_positive = sum(
            1 for p in posts
            if zh_filter.has_positive_signal(f"{p.title} {p.content}")
        )
        avg_replies = sum(p.num_comments for p in posts) / len(posts) if posts else 0

        return {
            "name": name,
            "count": len(posts),
            "with_content": with_content,
            "with_comments": with_comments,
            "has_positive": has_positive,
            "avg_replies": avg_replies,
            "elapsed": elapsed,
            "posts": posts,
            "error": None,
        }
    except Exception as e:
        return {
            "name": name, "count": 0, "with_content": 0, "with_comments": 0,
            "has_positive": 0, "avg_replies": 0, "elapsed": time.time() - start,
            "posts": [], "error": str(e),
        }


async def main():
    token = settings.v2ex_token
    print(f"{'=' * 80}")
    print(f"  V2EX COLLECTOR LIVE TEST")
    print(f"  Token: {'configured' if token else 'NOT SET (v1 fallback)'}")
    print(f"  Negative keywords: {len(DEFAULT_NEGATIVE_KEYWORDS_ZH)}")
    print(f"  Max age: 72h | Empty content min replies: 2")
    print(f"{'=' * 80}")

    collector = V2EXCollector(token=token, keyword_filter=zh_filter)
    all_results = []

    for name, config in SOURCES:
        result = await test_source(collector, name, config)
        all_results.append(result)

        if result["error"]:
            print(f"\n  ✗ {name}: ERROR ({result['elapsed']:.1f}s) — {result['error'][:100]}")
        else:
            r = result
            print(f"\n  {'─' * 60}")
            print(f"  {name} ({config['identifier']}) — {r['count']} posts in {r['elapsed']:.1f}s")
            print(f"    有正文: {r['with_content']}/{r['count']}  "
                  f"有回复内容: {r['with_comments']}/{r['count']}  "
                  f"含positive信号: {r['has_positive']}/{r['count']}  "
                  f"平均回复数: {r['avg_replies']:.1f}")

            # Show top 5 by score (reply count)
            if r["posts"]:
                print(f"    TOP 5:")
                for p in r["posts"][:5]:
                    title = p.title[:50] + "..." if len(p.title) > 50 else p.title
                    body = "有正文" if p.content.strip() else "无正文"
                    print(f"      [{p.score:>3} replies] {age_str(p.posted_at)} | {body} | {title}")

        await asyncio.sleep(1.0)  # rate limit courtesy

    # Summary
    total = sum(r["count"] for r in all_results)
    errors = sum(1 for r in all_results if r["error"])
    total_positive = sum(r["has_positive"] for r in all_results)
    total_with_content = sum(r["with_content"] for r in all_results)

    print(f"\n{'=' * 80}")
    print(f"  SUMMARY")
    print(f"{'=' * 80}")
    print(f"  {'Source':<20} {'Posts':>6} {'正文':>6} {'Positive':>9} {'AvgReply':>9} {'Time':>6}")
    print(f"  {'-'*20} {'-'*6} {'-'*6} {'-'*9} {'-'*9} {'-'*6}")

    for r in all_results:
        status = "ERR" if r["error"] else f"{r['count']:>6}"
        print(f"  {r['name']:<20} {status:>6} {r['with_content']:>6} "
              f"{r['has_positive']:>9} {r['avg_replies']:>8.1f} {r['elapsed']:>5.1f}s")

    print(f"  {'-'*20} {'-'*6} {'-'*6} {'-'*9} {'-'*9} {'-'*6}")
    print(f"  {'TOTAL':<20} {total:>6} {total_with_content:>6} {total_positive:>9}")
    print(f"\n  Errors: {errors} | Positive signal rate: {total_positive}/{total} "
          f"({total_positive/total*100:.0f}%)" if total else "")
    print()


if __name__ == "__main__":
    asyncio.run(main())
