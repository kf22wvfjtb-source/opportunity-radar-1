"""Live test script for all collectors.

Tests each collector against real APIs with seed configs.
Run from backend/: python scripts/test_collectors_live.py

No database dependency - purely tests collector HTTP calls.
"""

import asyncio
import logging
import sys
import time
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from app.config import settings
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.hn_collector import HNCollector
from app.collectors.v2ex_collector import V2EXCollector
from app.collectors.rss_collector import RSSCollector
from app.collectors.github_collector import GitHubCollector
from app.collectors.stackoverflow_collector import StackOverflowCollector
from app.collectors.producthunt_collector import ProductHuntCollector
from app.collectors.devto_collector import DevToCollector
from app.collectors.lobsters_collector import LobstersCollector
from app.collectors.discourse_collector import DiscourseCollector
from app.collectors.freelancer_collector import FreelancerCollector
from app.collectors.lemmy_collector import LemmyCollector
from app.collectors.juejin_collector import JuejinCollector
from app.collectors.sspai_collector import SSPAICollector

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("live_test")

# Keyword filters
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

zh_filter = KeywordFilter(
    positive=[
        "痛点", "吐槽", "难用", "受不了", "崩溃", "太慢了",
        "有没有工具", "有什么好用的", "求推荐", "替代品", "太贵了",
        "不好用", "需要一个", "有没有人做", "谁能做一个",
        "付费也行", "愿意付费", "值得买", "有没有开源的",
        "效率太低", "浪费时间", "折腾了半天", "踩坑",
        "有没有更好的", "想找个", "缺一个",
    ],
    negative=[
        "招聘", "求职", "面试", "简历", "薪资", "工资",
        "找工作", "内推", "校招", "社招",
    ],
)


# Test configs matching seed.py
TEST_CONFIGS = {
    "hn": [
        ("HN Top Stories", {"identifier": "topstories", "hot_limit": 30}),
        ("HN Ask Stories", {"identifier": "askstories", "hot_limit": 80}),
        ("HN Show Stories", {"identifier": "showstories", "hot_limit": 30}),
    ],
    "v2ex": [
        ("V2EX 创意", {"identifier": "create", "hot_limit": 40}),
        ("V2EX 程序员", {"identifier": "programmer", "hot_limit": 40}),
        ("V2EX 问与答", {"identifier": "qna", "hot_limit": 40}),
    ],
    "rss": [
        ("阮一峰博客", {"identifier": "https://www.ruanyifeng.com/blog/atom.xml", "hot_limit": 20, "language": "zh"}),
        ("InfoQ 中文", {"identifier": "https://www.infoq.cn/feed", "hot_limit": 30, "language": "zh"}),
    ],
    "github": [
        ("GitHub Opportunity Signals", {"identifier": '"someone should build" OR "wish there was" OR "would pay for" is:issue is:open', "hot_limit": 20, "type": "search"}),
    ],
    "stackoverflow": [
        ("SO Bounty", {"identifier": "bounty", "hot_limit": 30}),
        ("SO Tool Search", {"identifier": "tool_search", "hot_limit": 30}),
    ],
    "devto": [
        ("Dev.to Discuss Daily", {"identifier": "discuss_daily", "hot_limit": 30}),
        ("Dev.to Tag Help", {"identifier": "tag:help", "hot_limit": 30}),
        ("Dev.to Show Dev", {"identifier": "showdev", "hot_limit": 30}),
    ],
    "lobsters": [
        ("Lobsters Hottest", {"identifier": "hottest", "hot_limit": 30, "pages": 1}),
        ("Lobsters Ask", {"identifier": "ask", "hot_limit": 50}),
    ],
    "discourse": [
        ("Obsidian Forum", {"identifier": "latest", "hot_limit": 15, "instance_url": "https://forum.obsidian.md"}),
        ("Hugging Face Forum", {"identifier": "latest", "hot_limit": 15, "instance_url": "https://discuss.huggingface.co"}),
        ("Rust Forum", {"identifier": "latest", "hot_limit": 15, "instance_url": "https://users.rust-lang.org"}),
    ],
    "freelancer": [
        ("Freelancer SaaS", {"identifier": "search:saas tool", "hot_limit": 20}),
        ("Freelancer Automation", {"identifier": "search:automation software", "hot_limit": 20}),
    ],
    "lemmy": [
        ("Lemmy Technology", {"identifier": "community:technology", "hot_limit": 20, "instance_url": "https://lemmy.world"}),
        ("Lemmy Selfhosted", {"identifier": "community:selfhosted", "hot_limit": 20, "instance_url": "https://lemmy.world"}),
    ],
    "juejin": [
        ("掘金 前端", {"identifier": "cate:frontend", "hot_limit": 20, "language": "zh"}),
        ("掘金 后端", {"identifier": "cate:backend", "hot_limit": 20, "language": "zh"}),
    ],
    "sspai": [
        ("少数派 推荐", {"identifier": "recommended", "hot_limit": 20, "language": "zh"}),
    ],
}


def create_collectors() -> dict:
    collectors = {}
    collectors["hn"] = HNCollector(keyword_filter=en_filter)
    collectors["v2ex"] = V2EXCollector(token=settings.v2ex_token, keyword_filter=zh_filter)
    collectors["rss"] = RSSCollector(rsshub_url=settings.rsshub_url, keyword_filter=zh_filter)
    collectors["github"] = GitHubCollector(token=settings.github_token, keyword_filter=en_filter)
    collectors["stackoverflow"] = StackOverflowCollector(api_key=settings.stackoverflow_api_key, keyword_filter=en_filter)
    collectors["devto"] = DevToCollector(keyword_filter=en_filter)
    collectors["lobsters"] = LobstersCollector(keyword_filter=en_filter)
    collectors["discourse"] = DiscourseCollector(keyword_filter=en_filter)
    collectors["freelancer"] = FreelancerCollector(keyword_filter=en_filter)
    collectors["lemmy"] = LemmyCollector(keyword_filter=en_filter)
    collectors["juejin"] = JuejinCollector(keyword_filter=zh_filter)
    collectors["sspai"] = SSPAICollector(keyword_filter=zh_filter)

    # Optional collectors
    if settings.producthunt_token:
        collectors["producthunt"] = ProductHuntCollector(
            token=settings.producthunt_token, keyword_filter=en_filter,
        )
        TEST_CONFIGS["producthunt"] = [
            ("PH Today", {"identifier": "today", "hot_limit": 20, "min_votes": 10}),
        ]

    if settings.jike_refresh_token:
        from app.collectors.jike_collector import JikeCollector
        collectors["jike"] = JikeCollector(
            refresh_token=settings.jike_refresh_token, keyword_filter=zh_filter,
        )
        TEST_CONFIGS["jike"] = [
            ("即刻 效率工具搜索", {"identifier": "search:效率工具", "hot_limit": 20, "language": "zh"}),
            ("即刻 求推荐搜索", {"identifier": "search:求推荐", "hot_limit": 20, "language": "zh"}),
        ]

    return collectors


async def test_one(collector, name: str, config: dict) -> dict:
    """Test a single source config and return stats."""
    start = time.time()
    try:
        posts = await collector.collect(config)
        elapsed = time.time() - start

        # Sample titles
        samples = []
        for p in posts[:3]:
            title = p.title[:60] + "..." if len(p.title) > 60 else p.title
            samples.append(f"  - [{p.score:>4}] {title}")

        return {
            "name": name,
            "count": len(posts),
            "elapsed": elapsed,
            "error": None,
            "samples": samples,
        }
    except Exception as e:
        elapsed = time.time() - start
        return {
            "name": name,
            "count": 0,
            "elapsed": elapsed,
            "error": str(e),
            "samples": [],
        }


async def main():
    collectors = create_collectors()

    print("=" * 80)
    print(f"  LIVE COLLECTOR TEST — {len(collectors)} collectors, {sum(len(v) for v in TEST_CONFIGS.values())} sources")
    print("=" * 80)

    total_posts = 0
    total_errors = 0
    results_by_platform = {}

    for platform in TEST_CONFIGS:
        if platform not in collectors:
            print(f"\n⚠ {platform}: SKIPPED (no collector / missing API key)")
            continue

        collector = collectors[platform]
        configs = TEST_CONFIGS[platform]
        platform_results = []

        print(f"\n{'─' * 60}")
        print(f"  {platform.upper()}")
        print(f"{'─' * 60}")

        for source_name, config in configs:
            result = await test_one(collector, source_name, config)
            platform_results.append(result)

            if result["error"]:
                total_errors += 1
                print(f"  ✗ {source_name}: ERROR ({result['elapsed']:.1f}s)")
                print(f"    {result['error'][:100]}")
            else:
                total_posts += result["count"]
                status = "✓" if result["count"] > 0 else "○"
                print(f"  {status} {source_name}: {result['count']} posts ({result['elapsed']:.1f}s)")
                for s in result["samples"]:
                    print(s)

            # Rate limit courtesy
            await asyncio.sleep(1.0)

        results_by_platform[platform] = platform_results

    # Summary
    print(f"\n{'=' * 80}")
    print("  SUMMARY")
    print(f"{'=' * 80}")
    print(f"  {'Platform':<15} {'Sources':>8} {'Posts':>8} {'Errors':>8}")
    print(f"  {'-'*15} {'-'*8} {'-'*8} {'-'*8}")

    for platform, results in results_by_platform.items():
        posts = sum(r["count"] for r in results)
        errors = sum(1 for r in results if r["error"])
        print(f"  {platform:<15} {len(results):>8} {posts:>8} {errors:>8}")

    print(f"  {'-'*15} {'-'*8} {'-'*8} {'-'*8}")
    sources_total = sum(len(r) for r in results_by_platform.values())
    print(f"  {'TOTAL':<15} {sources_total:>8} {total_posts:>8} {total_errors:>8}")
    print()


if __name__ == "__main__":
    asyncio.run(main())
