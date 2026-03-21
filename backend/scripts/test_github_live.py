"""Live test for GitHub collector — run with a real GITHUB_TOKEN.

Usage: cd backend && python scripts/test_github_live.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# Load .env file for GITHUB_TOKEN
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from app.collectors.github_collector import GitHubCollector
from app.collectors.keyword_filter import KeywordFilter


async def main():
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print("WARNING: No GITHUB_TOKEN set — rate limit will be 60 req/hr")
    else:
        print(f"Using GITHUB_TOKEN: {token[:10]}...")

    kf = KeywordFilter(
        positive=["wish there was", "someone should build", "frustrated"],
        negative=["hiring", "job posting"],
    )
    collector = GitHubCollector(token=token, keyword_filter=kf)

    # Cover all 8 signal types + all 4 modes
    test_cases = [
        # ── Signal Type 1: Demand Gap ──
        {"name": "1. Demand Gap: Build Requests", "config": {
            "identifier": '"someone should build" OR "wish there was" OR "would pay for" is:issue is:open',
            "type": "search", "hot_limit": 20, "min_reactions": 0, "fetch_comments": True, "max_comments_per_issue": 3,
            "signal_type": "demand_gap",
        }},
        {"name": "1b. Demand Gap: Looking For Tool", "config": {
            "identifier": '"looking for a tool" OR "looking for a library" OR "is there a tool" is:issue is:open',
            "type": "search", "hot_limit": 20, "min_reactions": 0, "fetch_comments": False,
            "signal_type": "demand_gap",
        }},

        # ── Signal Type 2: Alternative Demand ──
        {"name": "2. Alternative: Frustrated With", "config": {
            "identifier": '"alternative to" OR "replacement for" OR "frustrated with" is:issue is:open',
            "type": "search", "hot_limit": 20, "min_reactions": 2, "fetch_comments": False,
            "signal_type": "alternative",
        }},

        # ── Signal Type 3: Workaround ──
        {"name": "3. Workaround: Current Workaround", "config": {
            "identifier": '"as a workaround" OR "my workaround" OR "ugly workaround" is:issue is:open',
            "type": "search", "hot_limit": 20, "min_reactions": 2, "fetch_comments": False,
            "signal_type": "workaround",
        }},

        # ── Signal Type 4: Abandoned ──
        {"name": "4. Abandoned: Deprecated/Unmaintained", "config": {
            "identifier": '"is deprecated" OR "is abandoned" OR "no longer maintained" is:issue is:open',
            "type": "search", "hot_limit": 20, "min_reactions": 3, "fetch_comments": False,
            "signal_type": "abandoned",
        }},

        # ── Signal Type 5: Integration Gap ──
        {"name": "5. Integration: Automate / No Integration", "config": {
            "identifier": '"doesn\'t integrate" OR "no integration" OR "repetitive task" is:issue is:open reactions:>3',
            "type": "search", "hot_limit": 20, "min_reactions": 3, "fetch_comments": False,
            "signal_type": "integration",
        }},

        # ── Signal Type 6: Feature Gap (labels) ──
        {"name": "6. Feature Gap: feature-request label", "config": {
            "identifier": "label:feature-request is:issue is:open reactions:>5",
            "type": "search", "hot_limit": 20, "min_reactions": 5, "fetch_comments": False,
            "signal_type": "feature_gap",
        }},
        {"name": "6b. Feature Gap: enhancement label", "config": {
            "identifier": "label:enhancement is:issue is:open reactions:>10",
            "type": "search", "hot_limit": 20, "min_reactions": 10, "fetch_comments": False,
            "signal_type": "feature_gap",
        }},

        # ── Signal Type 7: Unresolved Pain ──
        {"name": "7. Unresolved: High Reactions No Assignee", "config": {
            "identifier": "is:issue is:open reactions:>20 no:assignee",
            "type": "search", "hot_limit": 20, "min_reactions": 10, "fetch_comments": False,
            "signal_type": "unresolved_pain",
        }},

        # ── Signal Type 8: Trending Issues ──
        {"name": "8. Trending: Recent High Reactions", "config": {
            "identifier": "is:issue is:open reactions:>5",
            "type": "search", "hot_limit": 20, "min_reactions": 3, "fetch_comments": False,
            "signal_type": "trending", "max_age_days": 30,
        }},

        # ── Discussion (GraphQL) ──
        {"name": "D1. Discussion: Wish There Was", "config": {
            "identifier": '"wish there was" OR "looking for" OR "anyone know of" is:open',
            "type": "discussion", "hot_limit": 10, "min_reactions": 2, "min_repo_stars": 100,
            "signal_type": "discussion",
        }},
        {"name": "D2. Discussion: Feature Request", "config": {
            "identifier": '"feature request" OR "proposal" OR "would be nice" is:open',
            "type": "discussion", "hot_limit": 10, "min_reactions": 2, "min_repo_stars": 100,
            "signal_type": "discussion",
        }},

        # ── Repo Issues ──
        {"name": "R1. Repo: vscode feature-request", "config": {
            "identifier": "microsoft/vscode",
            "type": "repo_issues", "hot_limit": 10, "labels": "feature-request",
            "signal_type": "repo_monitor",
        }},
        {"name": "R2. Repo: ollama feature request", "config": {
            "identifier": "ollama/ollama",
            "type": "repo_issues", "hot_limit": 10, "labels": "feature request",
            "signal_type": "repo_monitor",
        }},

        # ── Trending Repos ──
        {"name": "T1. Trending: New High Stars (30d)", "config": {
            "identifier": "stars:>100",
            "type": "trending", "hot_limit": 10, "max_age_days": 30,
            "signal_type": "trending_repo",
        }},
        {"name": "T2. Trending: Dev Tools", "config": {
            "identifier": '"developer tool" OR "dev tool" OR "CLI tool" stars:>30',
            "type": "trending", "hot_limit": 10, "max_age_days": 30,
            "signal_type": "trending_repo",
        }},
    ]

    total = 0
    summary = []

    for tc in test_cases:
        print(f"\n{'='*70}")
        print(f"  {tc['name']}")
        print(f"  Query: {tc['config']['identifier'][:80]}")
        print(f"{'='*70}")
        try:
            results = await collector.collect(tc["config"])
            count = len(results)
            total += count
            summary.append((tc["name"], count))
            print(f"  Results: {count}")

            for i, r in enumerate(results[:3]):
                print(f"\n  [{i+1}] {r.title[:90]}")
                print(f"      URL: {r.url}")
                print(f"      Score: {r.score} | Comments: {r.num_comments} | Type: {r.metadata_extra.get('github_item_type')}")
                if r.metadata_extra.get("repo_stars"):
                    print(f"      Repo Stars: {r.metadata_extra['repo_stars']}")
                if r.top_comments:
                    print(f"      Top comment: {r.top_comments[0]['body'][:120]}...")
            if count > 3:
                print(f"\n  ... and {count - 3} more")
        except Exception as e:
            summary.append((tc["name"], f"ERROR: {e}"))
            print(f"  ERROR: {e}")

    # Summary
    print(f"\n\n{'='*70}")
    print(f"  SUMMARY")
    print(f"{'='*70}")
    for name, count in summary:
        status = f"{count:>3} results" if isinstance(count, int) else count
        print(f"  {name:<50} {status}")
    print(f"\n  TOTAL: {total} results (across {len(test_cases)} queries)")
    print(f"  Note: Full seed has 69 queries; this test covers 16 representative ones")


if __name__ == "__main__":
    asyncio.run(main())
