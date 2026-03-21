"""Live test: Jike collector — all sources from seed.

Run from backend/: python scripts/test_jike_live.py
"""

import asyncio
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from app.config import settings
from app.collectors.keyword_filter import KeywordFilter
from app.collectors.jike_collector import JikeCollector
from app.services.seed import JIKE_SOURCES

ZH_POSITIVE = [
    "痛点", "吐槽", "难用", "受不了", "崩溃", "太慢了",
    "有没有工具", "有什么好用的", "求推荐", "替代品", "太贵了",
    "不好用", "需要一个", "有没有人做", "谁能做一个",
    "付费也行", "愿意付费", "值得买", "有没有开源的",
    "效率太低", "浪费时间", "折腾了半天", "踩坑",
    "有没有更好的", "想找个", "缺一个",
]

ZH_NEGATIVE = [
    "招聘", "求职", "面试", "简历", "薪资", "工资",
    "找工作", "内推", "校招", "社招",
    "出闲置", "二手", "转让", "收一个", "出一个",
    "梯子", "机场", "科学上网", "翻墙", "节点推荐",
    "追剧", "番剧", "电视剧", "综艺",
    "steam", "ps5", "switch", "xbox", "游戏推荐",
    "签到", "打卡", "灌水",
    "租房", "房租", "装修",
]

zh_filter = KeywordFilter(positive=ZH_POSITIVE, negative=ZH_NEGATIVE)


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
    print(f"     Likes:          {min(scores)} ~ {max(scores)}  (avg {sum(scores)/len(scores):.0f})")
    print(f"     Comments:       {min(comment_counts)} ~ {max(comment_counts)}  (scraped bodies: {total_comments})")
    print(f"     Content len:    {min(content_lens)} ~ {max(content_lens)} chars  (avg {sum(content_lens)/len(content_lens):.0f})")
    print(f"     Age:            {format_age(max(p.posted_at for p in posts))} ~ {format_age(min(p.posted_at for p in posts))}")

    # Quality checks
    empty_content = sum(1 for p in posts if len(p.content) < 20)
    no_comments = sum(1 for p in posts if not p.top_comments)
    has_positive = sum(1 for p in posts if zh_filter.has_positive_signal(f"{p.title} {p.content}"))

    issues = []
    if empty_content: issues.append(f"short content: {empty_content}")
    if no_comments == len(posts): issues.append(f"no comments scraped at all")
    print(f"     Quality:        {'✅ all good' if not issues else '⚠️  ' + ', '.join(issues)}")
    print(f"     Positive signal: {has_positive}/{len(posts)} ({has_positive/len(posts)*100:.0f}%)")
    print(f"     With comments:  {len(posts) - no_comments}/{len(posts)}")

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
    if not settings.jike_refresh_token:
        print("❌ JIKE_REFRESH_TOKEN not set in .env")
        sys.exit(1)

    print(f"🚀 Jike — Full Source Test ({len(JIKE_SOURCES)} sources)")
    print(f"   Token: {settings.jike_refresh_token[:8]}...")

    collector = JikeCollector(
        refresh_token=settings.jike_refresh_token,
        keyword_filter=zh_filter,
    )

    all_posts = []
    source_stats = []

    for src in JIKE_SOURCES:
        config = {**src.get("config", {}), "identifier": src["identifier"]}
        posts = await test_source(collector, src["name"], config)
        all_posts.extend(posts)
        source_stats.append((src["name"], src["identifier"], len(posts)))
        await asyncio.sleep(0.5)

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
        id_sources = {}
        for p in all_posts:
            id_sources.setdefault(p.source_id, []).append(p.community)
        dup_examples = [(sid, srcs) for sid, srcs in id_sources.items() if len(srcs) > 1]
        print(f"\n  ⚠️  Duplicate examples:")
        for sid, srcs in dup_examples[:5]:
            post = next(p for p in all_posts if p.source_id == sid)
            print(f"     {post.title[:60]}  →  sources: {srcs}")

    # Overall quality
    total_with_comments = sum(1 for p in all_posts if p.top_comments)
    total_comments_scraped = sum(len(p.top_comments) for p in all_posts)
    total_positive = sum(1 for p in all_posts if zh_filter.has_positive_signal(f"{p.title} {p.content}"))

    print(f"\n  Quality metrics:")
    print(f"     Posts with scraped comments: {total_with_comments}/{len(all_posts)}")
    print(f"     Total comment bodies:        {total_comments_scraped}")
    print(f"     Positive signal rate:         {total_positive}/{len(all_posts)} ({total_positive/len(all_posts)*100:.0f}%)" if all_posts else "")

    # Community distribution
    communities = Counter(p.community for p in all_posts)
    print(f"\n  Community distribution:")
    for comm, cnt in communities.most_common():
        print(f"     {comm:<35} {cnt:>4}")


if __name__ == "__main__":
    asyncio.run(main())
