"""Quick test: collect from NEW sources only, then run Stage 1 on results."""
import asyncio
import logging
import sys
import time
from collections import defaultdict

sys.path.insert(0, "src")
logging.basicConfig(level=logging.WARNING, format="%(message)s")

NEW_SOURCE_IDS = [
    # RSSHub sources
    "juejin/trending/ai/weekly", "juejin/trending/frontend/weekly",
    "juejin/trending/backend/weekly", "juejin/trending/all/weekly",
    "juejin/trending/career/weekly",
    "huxiu/search/SaaS", "huxiu/search/AI",
    "huxiu/search/%E5%88%9B%E4%B8%9A", "huxiu/search/%E7%8B%AC%E7%AB%8B%E5%BC%80%E5%8F%91",
    "36kr/information/technology", "36kr/search/articles/SaaS",
    "36kr/search/articles/%E6%95%88%E7%8E%87%E5%B7%A5%E5%85%B7",
    "wechat/sogou/%E7%8B%AC%E7%AB%8B%E5%BC%80%E5%8F%91",
    "wechat/sogou/AI%E5%B7%A5%E5%85%B7",
    "wechat/sogou/SaaS%E5%88%9B%E4%B8%9A",
    "wechat/sogou/%E6%95%88%E7%8E%87%E5%B7%A5%E5%85%B7%E6%8E%A8%E8%8D%90",
    "infoq/recommend", "oschina/news",
    "sspai/tag/%E5%BA%94%E7%94%A8%E6%8E%A8%E8%8D%90",
    # Discourse
    "latest@community.n8n.io", "latest@forum.cursor.com",
    # Hashnode
    "tag:ai", "tag:python", "tag:javascript", "tag:devops",
    # EchoJS
    "top", "latest",
]

async def main():
    from app.config import settings
    from app.services.pipeline_factory import create_collectors
    from app.models.database import async_session
    from app.repos.source_repo import SourceRepo
    from app.analyzers.stage1_filter import RoughFilter
    from app.llm import get_llm_provider

    collectors = create_collectors()
    async with async_session() as db:
        source_repo = SourceRepo(db)
        all_sources = await source_repo.list_all_active_sources()

    # Filter to new sources only
    sources = [s for s in all_sources if s.identifier in NEW_SOURCE_IDS]
    print(f"Testing {len(sources)} new sources...\n")

    all_posts = []
    for src in sources:
        collector = collectors.get(src.platform)
        if not collector:
            print(f"  ✗ {src.platform}/{src.identifier}: no collector")
            continue
        try:
            config = {"identifier": src.identifier, "hot_limit": 25}
            if src.config:
                for k, v in src.config.items():
                    if k not in config:
                        config[k] = v
            posts = await asyncio.wait_for(collector.collect(config), timeout=30)
            if posts:
                all_posts.extend(posts)
                print(f"  ✓ {src.platform}/{src.identifier}: {len(posts)} posts")
            else:
                print(f"  · {src.platform}/{src.identifier}: 0 posts")
        except asyncio.TimeoutError:
            print(f"  ✗ {src.platform}/{src.identifier}: TIMEOUT")
        except Exception as e:
            print(f"  ✗ {src.platform}/{src.identifier}: {type(e).__name__}: {str(e)[:60]}")

    print(f"\n{'='*60}")
    print(f"COLLECTION: {len(all_posts)} posts from new sources")
    print(f"{'='*60}")

    if not all_posts:
        return

    # Convert CollectedPost dataclasses to dicts (Stage 1 expects dicts)
    posts_as_dicts = [
        {
            "source_id": p.source_id, "source": p.source, "community": p.community,
            "language": p.language, "title": p.title, "content": p.content,
            "top_comments": p.top_comments, "url": getattr(p, "url", ""),
            "score": p.score, "num_comments": p.num_comments,
            "author": p.author, "posted_at": p.posted_at,
        }
        for p in all_posts
    ]

    # Stage 1 filter
    # filter_batch returns ONLY posts that passed (has_pain_point=True)
    print(f"\nRunning Stage 1 on {len(posts_as_dicts)} posts...")
    logging.getLogger("app.analyzers.stage1_filter").setLevel(logging.DEBUG)
    llm = get_llm_provider()
    rough_filter = RoughFilter(llm)

    t0 = time.time()
    passed = await rough_filter.filter_batch(posts_as_dicts)
    elapsed = time.time() - t0

    print(f"\n{'='*60}")
    print(f"STAGE 1: {len(posts_as_dicts)} → {len(passed)} passed ({100*len(passed)/len(posts_as_dicts):.0f}%) in {elapsed:.0f}s")
    print(f"{'='*60}")

    # Per-source pass rate (need to count all posts per source, not just passed)
    total_by_src = defaultdict(int)
    for p in posts_as_dicts:
        total_by_src[p.get("source", "?")] += 1
    passed_by_src = defaultdict(int)
    for r in passed:
        passed_by_src[r.get("source", "?")] += 1

    print(f"\n{'Source':<45} {'Pass':>5} {'Tot':>5} {'Rate':>5}")
    print("-" * 65)
    for s in sorted(total_by_src, key=lambda x: -passed_by_src.get(x, 0)):
        p = passed_by_src.get(s, 0)
        t = total_by_src[s]
        print(f"{s[:44]:<45} {p:>5} {t:>5} {100*p/t:>4.0f}%")

    # Pain types
    pain_types = defaultdict(int)
    for r in passed:
        pain_types[r.get("pain_type", "?")] += 1
    print(f"\nPain types: {dict(sorted(pain_types.items(), key=lambda x: -x[1]))}")

    # Top 10
    top = sorted(passed, key=lambda r: -r.get("opportunity_score", 0))[:10]
    print(f"\nTop 10 highest-scoring:")
    for i, r in enumerate(top, 1):
        print(f"  {i}. [{r.get('opportunity_score',0)}] ({r.get('pain_type','?')}) {r.get('source','?')[:30]}")
        print(f"     {r.get('title','?')[:70]}")

asyncio.run(main())
