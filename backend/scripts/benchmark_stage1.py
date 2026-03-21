"""
Benchmark Stage 1 filtering: OLD (per-post) vs NEW (batch chunk).

Runs collection first, then filters the same posts with both approaches,
recording timing, LLM call counts, and token usage.

Usage:
    cd backend && python -m scripts.benchmark_stage1
"""
import asyncio
import logging
import sys
import time
import json
from collections import defaultdict
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("benchmark")

for name in ("httpx", "httpcore", "hpack", "urllib3"):
    logging.getLogger(name).setLevel(logging.WARNING)


class LLMCallTracker:
    """Wraps an LLM provider to track call count and token usage."""

    def __init__(self, real_llm):
        self.real_llm = real_llm
        self.call_count = 0
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_prompt_chars = 0

    async def analyze(self, prompt: str, model: str = "standard",
                      system_prompt: str | None = None, timeout: float | None = None) -> str:
        self.call_count += 1
        self.total_prompt_chars += len(prompt) + (len(system_prompt) if system_prompt else 0)

        # Intercept the real client to capture token usage
        response = await self.real_llm.analyze(prompt, model, system_prompt, timeout=timeout)
        return response


async def run_collection():
    """Run all collectors and return collected posts."""
    from app.models.database import async_session
    from app.repos.source_repo import SourceRepo
    from app.services.pipeline_factory import create_collectors

    collectors = create_collectors()

    async with async_session() as session:
        source_repo = SourceRepo(session)
        sources = await source_repo.list_all_active_sources()

    logger.info(f"Found {len(sources)} active sources")

    all_posts = []
    sem = asyncio.Semaphore(10)

    async def collect_one(source):
        platform = source.platform
        collector = collectors.get(platform)
        if not collector:
            return [], platform

        config = {
            "identifier": source.identifier,
            "hot_limit": (source.config or {}).get("hot_limit", 50),
            "new_limit": (source.config or {}).get("new_limit", 30),
        }
        if source.config:
            for k, v in source.config.items():
                if k not in config:
                    config[k] = v

        async with sem:
            try:
                posts = await collector.collect(config)
                return posts, platform
            except Exception as e:
                logger.error(f"FAILED {platform}/{source.identifier}: {e}")
                return [], platform

    results = await asyncio.gather(*[collect_one(s) for s in sources])

    source_breakdown = defaultdict(int)
    for posts, platform in results:
        if posts:
            all_posts.extend(posts)
            source_breakdown[platform] += len(posts)

    # Dedup
    seen = set()
    deduped = []
    for p in all_posts:
        if p.source_id not in seen:
            seen.add(p.source_id)
            deduped.append(p)

    return deduped, dict(source_breakdown)


async def run_new_batch_filter(posts_for_filter, llm):
    """Run Stage 1 with NEW batch chunk approach."""
    from app.analyzers.stage1_filter import RoughFilter

    tracker = LLMCallTracker(llm)
    rf = RoughFilter(llm=tracker)

    t0 = time.monotonic()
    filtered = await rf.filter_batch(posts_for_filter)
    elapsed = time.monotonic() - t0

    return {
        "method": "NEW (batch chunk, size=15)",
        "elapsed_s": round(elapsed, 1),
        "input_posts": len(posts_for_filter),
        "output_posts": len(filtered),
        "pass_rate": round(len(filtered) / max(len(posts_for_filter), 1) * 100, 1),
        "llm_calls": tracker.call_count,
        "total_prompt_chars": tracker.total_prompt_chars,
        "filtered_posts": filtered,
    }


async def run_old_single_filter(posts_for_filter, llm):
    """Run Stage 1 with OLD per-post approach (simulated)."""
    from app.analyzers.stage1_filter import RoughFilter

    tracker = LLMCallTracker(llm)
    rf = RoughFilter(llm=tracker)

    # Simulate old behavior: call filter_post for each post individually
    t0 = time.monotonic()
    semaphore = asyncio.Semaphore(10)
    filtered = []

    async def _filter_one(post):
        async with semaphore:
            comments_text = ""
            if post.get("top_comments"):
                comments_text = "\n".join(
                    f"- {c.get('body', '')}" for c in post["top_comments"][:5]
                )
            result = await rf.filter_post(
                source_id=post["source_id"],
                title=post["title"],
                content=post.get("content", ""),
                comments=comments_text,
                platform=post.get("source", ""),
                community=post.get("community", ""),
            )
            if result.has_pain_point:
                post["filter_keywords"] = result.keywords
                post["pain_type"] = result.pain_type
                filtered.append(post)

    await asyncio.gather(*[_filter_one(p) for p in posts_for_filter])
    elapsed = time.monotonic() - t0

    return {
        "method": "OLD (per-post, concurrency=10)",
        "elapsed_s": round(elapsed, 1),
        "input_posts": len(posts_for_filter),
        "output_posts": len(filtered),
        "pass_rate": round(len(filtered) / max(len(posts_for_filter), 1) * 100, 1),
        "llm_calls": tracker.call_count,
        "total_prompt_chars": tracker.total_prompt_chars,
    }


def estimate_cost(total_prompt_chars: int, llm_calls: int) -> dict:
    """Estimate cost based on Qwen3.5-Flash pricing."""
    # Rough estimate: 1 char ≈ 0.4 tokens for mixed EN/ZH
    est_input_tokens = int(total_prompt_chars * 0.4)
    # Estimate output: ~100 tokens per post result in batch, ~50 per single
    est_output_tokens = llm_calls * 200  # rough average

    # Qwen3.5-Flash: $0.10/M input, $0.40/M output
    input_cost = est_input_tokens / 1_000_000 * 0.10
    output_cost = est_output_tokens / 1_000_000 * 0.40

    return {
        "est_input_tokens": est_input_tokens,
        "est_output_tokens": est_output_tokens,
        "input_cost_usd": round(input_cost, 5),
        "output_cost_usd": round(output_cost, 5),
        "total_cost_usd": round(input_cost + output_cost, 5),
        "total_cost_rmb": round((input_cost + output_cost) * 7.2, 4),
    }


async def main():
    from app.llm import get_llm_provider

    llm = get_llm_provider()

    # ── Step 1: Collection ──
    print(f"\n{'='*70}")
    print("  STEP 1: COLLECTION")
    print(f"{'='*70}\n")

    t_collect_start = time.monotonic()
    all_posts, source_breakdown = await run_collection()
    t_collect = time.monotonic() - t_collect_start

    print(f"\n  Collection time: {t_collect:.1f}s")
    print(f"  Total posts: {len(all_posts)} (deduped)")
    for platform, count in sorted(source_breakdown.items(), key=lambda x: -x[1]):
        print(f"    {platform:<18} {count:>5} posts")

    # Prepare posts for filter (same format as pipeline.py)
    posts_for_filter = [
        {
            "source_id": p.source_id,
            "source": p.source,
            "community": p.community,
            "language": p.language,
            "title": p.title,
            "content": p.content,
            "top_comments": p.top_comments,
            "url": getattr(p, "url", ""),
            "score": p.score,
            "num_comments": p.num_comments,
            "author": p.author,
            "posted_at": p.posted_at,
        }
        for p in all_posts
    ]

    # Sample for fair comparison (old method is too slow for full set)
    import copy
    import random
    SAMPLE_SIZE = 200
    if len(posts_for_filter) > SAMPLE_SIZE:
        random.seed(42)  # reproducible
        sampled = random.sample(posts_for_filter, SAMPLE_SIZE)
        print(f"\n  Sampled {SAMPLE_SIZE} posts for OLD vs NEW comparison (full set too large for OLD method)")
    else:
        sampled = posts_for_filter

    # Also run NEW on full set for real metrics
    print(f"\n{'='*70}")
    print(f"  STEP 2a: NEW BATCH FILTER — FULL SET ({len(posts_for_filter)} posts)")
    print(f"{'='*70}\n")

    posts_full_new = copy.deepcopy(posts_for_filter)
    full_new_result = await run_new_batch_filter(posts_full_new, llm)
    full_new_cost = estimate_cost(full_new_result["total_prompt_chars"], full_new_result["llm_calls"])

    print(f"  Time:        {full_new_result['elapsed_s']}s")
    print(f"  LLM calls:   {full_new_result['llm_calls']}")
    print(f"  Input posts:  {full_new_result['input_posts']}")
    print(f"  Output posts: {full_new_result['output_posts']} ({full_new_result['pass_rate']}%)")
    print(f"  Prompt chars: {full_new_result['total_prompt_chars']:,}")
    print(f"  Est. tokens:  {full_new_cost['est_input_tokens']:,} in + {full_new_cost['est_output_tokens']:,} out")
    print(f"  Est. cost:    ${full_new_cost['total_cost_usd']} (¥{full_new_cost['total_cost_rmb']})")

    # ── Step 2b: Sampled comparison ──
    print(f"\n{'='*70}")
    print(f"  STEP 2b: NEW BATCH FILTER — SAMPLE ({len(sampled)} posts)")
    print(f"{'='*70}\n")

    posts_copy_new = copy.deepcopy(sampled)
    posts_copy_old = copy.deepcopy(sampled)

    new_result = await run_new_batch_filter(posts_copy_new, llm)
    new_cost = estimate_cost(new_result["total_prompt_chars"], new_result["llm_calls"])

    print(f"  Time:        {new_result['elapsed_s']}s")
    print(f"  LLM calls:   {new_result['llm_calls']}")
    print(f"  Input posts:  {new_result['input_posts']}")
    print(f"  Output posts: {new_result['output_posts']} ({new_result['pass_rate']}%)")
    print(f"  Prompt chars: {new_result['total_prompt_chars']:,}")
    print(f"  Est. tokens:  {new_cost['est_input_tokens']:,} in + {new_cost['est_output_tokens']:,} out")
    print(f"  Est. cost:    ${new_cost['total_cost_usd']} (¥{new_cost['total_cost_rmb']})")

    # ── Step 3: OLD per-post filter ──
    print(f"\n{'='*70}")
    print("  STEP 3: OLD PER-POST FILTER (concurrency=10)")
    print(f"{'='*70}\n")

    old_result = await run_old_single_filter(posts_copy_old, llm)
    old_cost = estimate_cost(old_result["total_prompt_chars"], old_result["llm_calls"])

    print(f"  Time:        {old_result['elapsed_s']}s")
    print(f"  LLM calls:   {old_result['llm_calls']}")
    print(f"  Input posts:  {old_result['input_posts']}")
    print(f"  Output posts: {old_result['output_posts']} ({old_result['pass_rate']}%)")
    print(f"  Prompt chars: {old_result['total_prompt_chars']:,}")
    print(f"  Est. tokens:  {old_cost['est_input_tokens']:,} in + {old_cost['est_output_tokens']:,} out")
    print(f"  Est. cost:    ${old_cost['total_cost_usd']} (¥{old_cost['total_cost_rmb']})")

    # ── Comparison Report (sampled) ──
    print(f"\n{'='*70}")
    print(f"  COMPARISON REPORT (on {len(sampled)} sampled posts)")
    print(f"{'='*70}")

    speedup = old_result["elapsed_s"] / max(new_result["elapsed_s"], 0.1)
    call_reduction = (1 - new_result["llm_calls"] / max(old_result["llm_calls"], 1)) * 100
    cost_saving = (1 - new_cost["total_cost_usd"] / max(old_cost["total_cost_usd"], 0.00001)) * 100

    print(f"\n  {'Metric':<25} {'OLD':>15} {'NEW':>15} {'Change':>15}")
    print(f"  {'-'*25} {'-'*15} {'-'*15} {'-'*15}")
    print(f"  {'Time (s)':<25} {old_result['elapsed_s']:>15} {new_result['elapsed_s']:>15} {speedup:>14.1f}x")
    print(f"  {'LLM calls':<25} {old_result['llm_calls']:>15} {new_result['llm_calls']:>15} {call_reduction:>14.1f}%")
    print(f"  {'Posts passed':<25} {old_result['output_posts']:>15} {new_result['output_posts']:>15} {'':>15}")
    print(f"  {'Pass rate':<25} {old_result['pass_rate']:>14}% {new_result['pass_rate']:>14}% {'':>15}")
    print(f"  {'Cost (USD)':<25} {'$'+str(old_cost['total_cost_usd']):>15} {'$'+str(new_cost['total_cost_usd']):>15} {cost_saving:>14.1f}%")
    print(f"  {'Cost (RMB)':<25} {'¥'+str(old_cost['total_cost_rmb']):>15} {'¥'+str(new_cost['total_cost_rmb']):>15} {'':>15}")

    # Extrapolate to full set
    full_count = len(posts_for_filter)
    scale = full_count / max(len(sampled), 1)
    print(f"\n  --- Extrapolated to full {full_count} posts ---")
    print(f"  OLD estimated time:  {old_result['elapsed_s'] * scale:.0f}s ({old_result['elapsed_s'] * scale / 60:.1f} min)")
    print(f"  OLD estimated calls: {int(old_result['llm_calls'] * scale)}")
    old_full_cost = estimate_cost(int(old_result["total_prompt_chars"] * scale), int(old_result["llm_calls"] * scale))
    print(f"  OLD estimated cost:  ${old_full_cost['total_cost_usd']} (¥{old_full_cost['total_cost_rmb']})")
    print(f"  NEW actual time:     {full_new_result['elapsed_s']}s")
    print(f"  NEW actual calls:    {full_new_result['llm_calls']}")
    print(f"  NEW actual cost:     ${full_new_cost['total_cost_usd']} (¥{full_new_cost['total_cost_rmb']})")

    print(f"\n  {'='*70}")
    print(f"  Timestamp: {datetime.now(timezone.utc).isoformat()}")
    total_benchmark_cost = old_cost['total_cost_usd'] + new_cost['total_cost_usd'] + full_new_cost['total_cost_usd']
    print(f"  Total benchmark cost this run: ${total_benchmark_cost:.4f} (¥{total_benchmark_cost * 7.2:.4f})")
    print(f"  {'='*70}\n")


if __name__ == "__main__":
    asyncio.run(main())
