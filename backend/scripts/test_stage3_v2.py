"""
End-to-end test for the new 3-step Stage 3 pipeline.
Runs Step 1 -> Step 2 -> Step 3 on a single mock cluster and prints results.

Usage:
    cd backend && python scripts/test_stage3_v2.py
"""
import asyncio
import json
import sys
import os

# Add src to path so app modules are importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app.analyzers.stage2_cluster import OpportunityCluster
from app.analyzers.stage3_evidence import EvidenceExtractor
from app.analyzers.stage3_research import MarketResearcher
from app.analyzers.stage3_synthesis import DeepSynthesizer
from app.llm import get_llm_provider


async def main():
    llm = get_llm_provider()

    cluster = OpportunityCluster(
        title="AI Code Review Tools",
        summary="Developers want automated code review that understands context",
        post_indices=[0, 1],
        posts=[
            {
                "title": "Why is code review still manual?",
                "content": "I spend 2 hours a day reviewing PRs. Copilot can write code but can't review it properly. We need something that understands our codebase conventions and catches real bugs, not just linting issues.",
                "source": "reddit",
                "community": "r/programming",
                "source_id": "r_001",
                "score": 234,
                "num_comments": 89,
                "url": "https://reddit.com/r/programming/1",
                "top_comments": [
                    {
                        "body": "Same here. 60% of my review comments are about style, not logic. A tool should handle that.",
                        "score": 45,
                        "author": "dev_frustrated",
                    },
                    {
                        "body": "I tried CodeRabbit but it misses context. Would pay $50/seat for something better.",
                        "score": 32,
                        "author": "startup_founder",
                    },
                ],
            },
            {
                "title": "Tired of superficial AI code review",
                "content": "Every AI review tool just does surface-level checks. None of them understand our architecture patterns.",
                "source": "hn",
                "community": "hackernews",
                "source_id": "hn_001",
                "score": 156,
                "num_comments": 67,
                "url": "https://news.ycombinator.com/item?id=001",
                "top_comments": [
                    {
                        "body": "Agreed. We built custom rules on top of CodeClimate but it's fragile.",
                        "score": 12,
                        "author": "tech_lead",
                    },
                ],
            },
        ],
    )

    data_signals = {
        "post_count": 2,
        "total_upvotes": 390,
        "total_comments": 156,
        "platform_count": 2,
        "avg_post_age_days": 3.0,
        "pay_signal_count": 1,
        "has_willingness_to_pay": True,
        "max_single_post_score": 234,
    }

    # -- Step 1: Evidence Extraction -------------------------------------------
    print("=" * 60)
    print("Step 1: Evidence Extraction")
    print("=" * 60)
    extractor = EvidenceExtractor(llm=llm)
    evidence = await extractor.extract(cluster)
    print(json.dumps(evidence, indent=2, ensure_ascii=False)[:2000])
    print(f"\n  pain_points: {len(evidence.get('pain_points', []))}")
    print(f"  user_quotes: {len(evidence.get('user_quotes', []))}")
    print(f"  mentioned_tools: {len(evidence.get('mentioned_tools', []))}")

    # -- Step 2: Market Research -----------------------------------------------
    print("\n" + "=" * 60)
    print("Step 2: Market Research (with web search)")
    print("=" * 60)
    researcher = MarketResearcher(llm=llm)
    research = await researcher.research(
        title=cluster.title,
        summary=cluster.summary,
        evidence=evidence,
        is_deep=True,
    )
    print(json.dumps(research, indent=2, ensure_ascii=False)[:2000])
    print(f"\n  competitors: {len(research.get('competitors', []))}")
    print(f"  open_source_options: {len(research.get('open_source_options', []))}")

    # -- Step 3: Deep Synthesis ------------------------------------------------
    print("\n" + "=" * 60)
    print("Step 3: Deep Synthesis")
    print("=" * 60)
    synthesizer = DeepSynthesizer(llm=llm)
    result = await synthesizer.synthesize(
        cluster=cluster,
        evidence=evidence,
        research=research,
        data_signals=data_signals,
        preference_profile="## Interests\n[abc12345] Full-stack development (3 evidence, recent)\n[def67890] AI/ML tooling (2 evidence, recent)",
        language="en",
        personalization_directive={
            "relevance_type": "core_match",
            "match_score": 7.5,
            "connection": "Directly relevant to dev workflow",
            "analysis_angle": "Focus on IDE integration angle",
        },
    )
    print(json.dumps(result, indent=2, ensure_ascii=False)[:3000])

    # -- Summary ---------------------------------------------------------------
    print("\n" + "=" * 60)
    print("Results Summary")
    print("=" * 60)
    for key in [
        "pain_score", "market_score", "competition_score",
        "feasibility_score", "timing_score", "monetization_score",
        "preference_match_score", "overall_score", "confidence_level",
    ]:
        print(f"  {key}: {result.get(key)}")
    print(f"  verdict: {result.get('verdict', '')[:100]}")

    # Verify key invariants
    print("\n" + "=" * 60)
    print("Invariant Checks")
    print("=" * 60)
    checks = {
        "user_voices injected (from evidence)": isinstance(result.get("user_voices"), list),
        "competitors injected (from research)": isinstance(result.get("competitors"), list),
        "overall_score is numeric": isinstance(result.get("overall_score"), (int, float)),
        "confidence_level is set": result.get("confidence_level") in ("high", "medium", "low"),
        "scoring_reasoning present": isinstance(result.get("scoring_reasoning"), dict),
        "action_plan present": isinstance(result.get("action_plan"), dict),
        "action_plan has bird_in_hand": bool(result.get("action_plan", {}).get("bird_in_hand")),
        "action_plan has first_move": bool(result.get("action_plan", {}).get("first_move")),
        "tldr has timing": bool(result.get("tldr", {}).get("timing")),
        "tldr has action": bool(result.get("tldr", {}).get("action")),
        "source_posts set": isinstance(result.get("source_posts"), list) and len(result.get("source_posts", [])) > 0,
    }
    all_pass = True
    for check, passed in checks.items():
        status = "PASS" if passed else "FAIL"
        if not passed:
            all_pass = False
        print(f"  [{status}] {check}")

    print("\n" + ("ALL CHECKS PASSED" if all_pass else "SOME CHECKS FAILED"))
    return 0 if all_pass else 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
