#!/usr/bin/env python3
"""Live test: collect from all RSS sources and report quantity + quality."""

import asyncio
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, "src")

from app.collectors.rss_collector import RSSCollector
from app.collectors.keyword_filter import KeywordFilter

# ── Keyword filters (same as pipeline_factory) ──────────────────────────────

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
        "出闲置", "二手", "转让", "收一个", "出一个",
        "梯子", "机场", "科学上网", "翻墙", "节点推荐",
        "追剧", "番剧", "电视剧", "综艺",
        "Steam", "PS5", "Switch", "Xbox", "游戏推荐",
        "签到", "打卡", "灌水",
        "租房", "房租", "装修",
    ],
)

# ── All RSS sources from seed.py ────────────────────────────────────────────

_AGE_DAILY = 72
_AGE_WEEKLY = 336
_AGE_BLOG = 1440

RSS_SOURCES = [
    {"name": "阮一峰博客", "identifier": "https://www.ruanyifeng.com/blog/atom.xml", "config": {"hot_limit": 20, "language": "zh", "max_age_hours": _AGE_WEEKLY}},
    {"name": "InfoQ 中文", "identifier": "https://www.infoq.cn/feed", "config": {"hot_limit": 30, "language": "zh", "max_age_hours": _AGE_DAILY, "content_mode": "title_only"}},
    {"name": "小众软件", "identifier": "https://feeds.appinn.com/appinns/", "config": {"hot_limit": 20, "language": "zh", "max_age_hours": _AGE_WEEKLY}},
    {"name": "TLDR Tech", "identifier": "https://tldr.tech/rss", "config": {"hot_limit": 20, "language": "en", "max_age_hours": _AGE_DAILY, "content_mode": "title_only"}},
    {"name": "Changelog News", "identifier": "https://changelog.com/news/feed", "config": {"hot_limit": 30, "language": "en", "max_age_hours": _AGE_WEEKLY}},
    {"name": "SaaStr", "identifier": "https://saastr.com/feed/", "config": {"hot_limit": 15, "language": "en", "max_age_hours": _AGE_WEEKLY}},
    {"name": "TechCrunch Startups", "identifier": "https://techcrunch.com/category/startups/feed/", "config": {"hot_limit": 20, "language": "en", "max_age_hours": _AGE_DAILY}},
    {"name": "Pragmatic Engineer", "identifier": "https://blog.pragmaticengineer.com/rss/", "config": {"hot_limit": 15, "language": "en", "max_age_hours": _AGE_BLOG}},
    {"name": "InfoQ EN", "identifier": "https://feed.infoq.com/", "config": {"hot_limit": 20, "language": "en", "max_age_hours": _AGE_DAILY}},
    {"name": "Hacker Noon SaaS", "identifier": "https://hackernoon.com/tagged/saas/feed", "config": {"hot_limit": 15, "language": "en", "max_age_hours": _AGE_DAILY}},
    {"name": "YC Blog", "identifier": "https://www.ycombinator.com/blog/rss", "config": {"hot_limit": 15, "language": "en", "max_age_hours": _AGE_BLOG}},
    {"name": "Lenny's Newsletter", "identifier": "https://www.lennysnewsletter.com/feed", "config": {"hot_limit": 20, "language": "en", "max_age_hours": _AGE_WEEKLY}},
    {"name": "JavaScript Weekly", "identifier": "https://javascriptweekly.com/rss", "config": {"hot_limit": 10, "language": "en", "max_age_hours": _AGE_WEEKLY}},
    {"name": "Golang Weekly", "identifier": "https://golangweekly.com/rss", "config": {"hot_limit": 10, "language": "en", "max_age_hours": _AGE_WEEKLY}},
    {"name": "This Week in Rust", "identifier": "https://this-week-in-rust.org/atom.xml", "config": {"hot_limit": 10, "language": "en", "max_age_hours": _AGE_WEEKLY}},
    {"name": "PyCoder's Weekly", "identifier": "https://pycoders.com/feed", "config": {"hot_limit": 10, "language": "en", "max_age_hours": _AGE_WEEKLY}},
    {"name": "ThoughtWorks Insights", "identifier": "https://www.thoughtworks.com/rss/insights.xml", "config": {"hot_limit": 15, "language": "en", "max_age_hours": _AGE_BLOG}},
    {"name": "Benedict Evans", "identifier": "https://www.ben-evans.com/benedictevans?format=RSS", "config": {"hot_limit": 10, "language": "en", "max_age_hours": _AGE_BLOG}},
    {"name": "Martin Fowler", "identifier": "https://martinfowler.com/feed.atom", "config": {"hot_limit": 10, "language": "en", "max_age_hours": _AGE_BLOG}},
    {"name": "DHH", "identifier": "https://world.hey.com/dhh/feed.atom", "config": {"hot_limit": 10, "language": "en", "max_age_hours": _AGE_BLOG}},
    {"name": "Stratechery", "identifier": "https://stratechery.com/feed/", "config": {"hot_limit": 10, "language": "en", "max_age_hours": _AGE_WEEKLY}},
]


def age_str(ts: float) -> str:
    """Convert unix timestamp to human-readable age."""
    age_hours = (time.time() - ts) / 3600
    if age_hours < 24:
        return f"{age_hours:.0f}h ago"
    days = age_hours / 24
    if days < 30:
        return f"{days:.0f}d ago"
    return f"{days/30:.0f}mo ago"


async def main():
    collector = RSSCollector(keyword_filters={"en": en_filter, "zh": zh_filter})

    total_posts = 0
    total_filtered = 0
    all_results = []

    print("=" * 90)
    print("RSS LIVE DATA TEST")
    print("=" * 90)

    for src in RSS_SOURCES:
        name = src["name"]
        config = {**src["config"], "identifier": src["identifier"]}
        lang = config["language"]

        # Collect without filter first to see raw count
        raw_collector = RSSCollector()
        raw_posts = await raw_collector.collect(config)
        raw_count = len(raw_posts)

        # Collect with filter
        posts = await collector.collect(config)
        filtered_count = raw_count - len(posts)

        total_posts += len(posts)
        total_filtered += filtered_count

        status = "OK" if posts else "EMPTY"
        filter_note = f" (filtered {filtered_count})" if filtered_count else ""
        print(f"\n{'─' * 90}")
        print(f"[{status}] {name} ({lang}) — {len(posts)} posts{filter_note}")

        if not posts:
            print(f"  ⚠ No posts returned (raw feed had {raw_count} entries)")
            continue

        # Age range
        ages = [p.posted_at for p in posts]
        newest_age = age_str(max(ages))
        oldest_age = age_str(min(ages))
        print(f"  Age range: {newest_age} ~ {oldest_age}")

        # Content stats
        has_content = sum(1 for p in posts if len(p.content) > 50)
        avg_content_len = sum(len(p.content) for p in posts) // max(len(posts), 1)
        print(f"  Content: {has_content}/{len(posts)} have >50 chars, avg {avg_content_len} chars")

        # Sample titles (first 5)
        print(f"  Sample titles:")
        for p in posts[:5]:
            title = p.title[:70] + "..." if len(p.title) > 70 else p.title
            print(f"    • [{age_str(p.posted_at)}] {title}")

        all_results.append({
            "name": name,
            "lang": lang,
            "count": len(posts),
            "filtered": filtered_count,
            "avg_content": avg_content_len,
            "newest": newest_age,
            "oldest": oldest_age,
        })

    # ── Summary ──────────────────────────────────────────────────────────────
    print(f"\n{'=' * 90}")
    print(f"SUMMARY")
    print(f"{'=' * 90}")

    zh_posts = sum(r["count"] for r in all_results if r["lang"] == "zh")
    en_posts = sum(r["count"] for r in all_results if r["lang"] == "en")
    zh_sources = sum(1 for r in all_results if r["lang"] == "zh" and r["count"] > 0)
    en_sources = sum(1 for r in all_results if r["lang"] == "en" and r["count"] > 0)
    empty = [r["name"] for r in all_results if r["count"] == 0]

    print(f"  Total posts collected: {total_posts}")
    print(f"  Total filtered out:    {total_filtered}")
    print(f"  Chinese sources: {zh_sources} active, {zh_posts} posts")
    print(f"  English sources: {en_sources} active, {en_posts} posts")
    if empty:
        print(f"  Empty sources: {', '.join(empty)}")

    print(f"\n  Per-source breakdown:")
    print(f"  {'Source':<25} {'Lang':<5} {'Posts':>5} {'Filtered':>8} {'AvgLen':>7} {'Newest':<10}")
    print(f"  {'─'*25} {'─'*5} {'─'*5} {'─'*8} {'─'*7} {'─'*10}")
    for r in sorted(all_results, key=lambda x: x["count"], reverse=True):
        print(f"  {r['name']:<25} {r['lang']:<5} {r['count']:>5} {r['filtered']:>8} {r['avg_content']:>7} {r['newest']:<10}")


if __name__ == "__main__":
    asyncio.run(main())
