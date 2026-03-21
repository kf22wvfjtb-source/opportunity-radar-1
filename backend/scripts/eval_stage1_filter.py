"""Stage 1 Filter Quality Evaluation Script.

Samples posts from the database, runs them through Stage 1 filter,
and outputs passed/rejected posts for quality analysis.
"""
import asyncio
import json
import sys
import random
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from sqlalchemy import text
from app.models.database import engine, async_session
from app.analyzers.stage1_filter import RoughFilter
from app.llm import get_llm_provider


async def main():
    sample_size = int(sys.argv[1]) if len(sys.argv) > 1 else 200

    # Fetch recent posts
    async with engine.connect() as conn:
        r = await conn.execute(text(f"""
            SELECT source_id, source, community, language, title,
                   LEFT(content, 1000) as content, top_comments,
                   url, score, num_comments, author, posted_at
            FROM raw_posts
            WHERE collected_at >= (SELECT MAX(collected_at) - interval '1 day' FROM raw_posts)
            ORDER BY RANDOM()
            LIMIT {sample_size}
        """))
        rows = r.fetchall()

    print(f"Sampled {len(rows)} posts from latest collection run\n")

    # Convert to dicts (same format as pipeline)
    posts = []
    for row in rows:
        top_comments = row[6] if row[6] else []
        posts.append({
            "source_id": row[0],
            "source": row[1],
            "community": row[2],
            "language": row[3],
            "title": row[4],
            "content": row[5] or "",
            "top_comments": top_comments,
            "url": row[7] or "",
            "score": row[8],
            "num_comments": row[9],
            "author": row[10] or "",
            "posted_at": str(row[11]) if row[11] else "",
        })

    # Create filter
    llm = get_llm_provider()
    rough_filter = RoughFilter(llm=llm)

    # Run filter
    print("Running Stage 1 filter...")
    results = []
    chunks = [posts[i:i+15] for i in range(0, len(posts), 15)]
    for i, chunk in enumerate(chunks):
        chunk_results = await rough_filter.filter_chunk(chunk)
        for post, result in zip(chunk, chunk_results):
            results.append((post, result))
        print(f"  Chunk {i+1}/{len(chunks)} done")

    # Separate passed / rejected
    passed = [(p, r) for p, r in results if r.has_pain_point]
    rejected = [(p, r) for p, r in results if not r.has_pain_point]

    print(f"\n{'='*80}")
    print(f"RESULTS: {len(passed)} passed / {len(rejected)} rejected "
          f"(pass rate: {len(passed)/len(results)*100:.1f}%)")
    print(f"{'='*80}")

    # Platform breakdown
    platform_stats = {}
    for p, r in results:
        src = p["source"]
        if src not in platform_stats:
            platform_stats[src] = {"total": 0, "passed": 0}
        platform_stats[src]["total"] += 1
        if r.has_pain_point:
            platform_stats[src]["passed"] += 1

    print("\n## Pass rate by platform:")
    for src, stats in sorted(platform_stats.items(), key=lambda x: x[1]["total"], reverse=True):
        rate = stats["passed"] / stats["total"] * 100 if stats["total"] > 0 else 0
        print(f"  {src:20s} {stats['passed']:>3d}/{stats['total']:>3d} ({rate:5.1f}%)")

    # Pain type breakdown
    pain_types = {}
    for _, r in passed:
        pt = r.pain_type or "unknown"
        pain_types[pt] = pain_types.get(pt, 0) + 1
    print("\n## Pain type breakdown (passed posts):")
    for pt, cnt in sorted(pain_types.items(), key=lambda x: x[1], reverse=True):
        print(f"  {pt:25s} {cnt:>3d}")

    # Output all posts for review
    output = {
        "summary": {
            "total": len(results),
            "passed": len(passed),
            "rejected": len(rejected),
            "pass_rate": round(len(passed) / len(results) * 100, 1),
            "platform_stats": platform_stats,
            "pain_types": pain_types,
        },
        "passed_posts": [],
        "rejected_posts": [],
    }

    for p, r in passed:
        output["passed_posts"].append({
            "source": p["source"],
            "community": p["community"],
            "title": p["title"],
            "content": p["content"][:300],
            "score": p["score"],
            "num_comments": p["num_comments"],
            "keywords": r.keywords,
            "pain_type": r.pain_type,
        })

    for p, r in rejected:
        output["rejected_posts"].append({
            "source": p["source"],
            "community": p["community"],
            "title": p["title"],
            "content": p["content"][:300],
            "score": p["score"],
            "num_comments": p["num_comments"],
        })

    out_path = Path(__file__).parent / "stage1_eval_results.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\nFull results saved to {out_path}")

    # Print samples for quick review
    print(f"\n{'='*80}")
    print("PASSED SAMPLES (first 20):")
    print(f"{'='*80}")
    for i, (p, r) in enumerate(passed[:20]):
        print(f"\n[PASS {i+1}] {p['source']}/{p['community']} | score={p['score']} comments={p['num_comments']}")
        print(f"  Title: {p['title']}")
        print(f"  Content: {p['content'][:150]}")
        print(f"  Keywords: {r.keywords} | Type: {r.pain_type}")

    print(f"\n{'='*80}")
    print("REJECTED SAMPLES (first 30):")
    print(f"{'='*80}")
    for i, (p, r) in enumerate(rejected[:30]):
        print(f"\n[REJECT {i+1}] {p['source']}/{p['community']} | score={p['score']} comments={p['num_comments']}")
        print(f"  Title: {p['title']}")
        print(f"  Content: {p['content'][:150]}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
