"""Explore Product Hunt topics and their post volumes.

Run from backend/: python scripts/test_ph_topics.py
"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from app.config import settings

PH_API_URL = "https://api.producthunt.com/v2/api/graphql"

# Topics potentially relevant to opportunity discovery
CANDIDATE_TOPICS = [
    "developer-tools",
    "artificial-intelligence",
    "saas",
    "productivity",
    "no-code",
    "open-source",
    "api",
    "marketing",
    "design-tools",
    "fintech",
    "health-and-fitness",
    "education",
    "e-commerce",
    "analytics",
    "automation",
    "chrome-extensions",
    "messaging",
    "task-management",
    "hiring-and-recruiting",
    "web3",
]

TOPIC_INFO_QUERY = """
query($slug: String!) {
  topic(slug: $slug) {
    name
    slug
    description
    postsCount
  }
}
"""

TOPIC_RECENT_QUERY = """
query($first: Int!, $topic: String!, $postedAfter: DateTime, $order: PostsOrder) {
  posts(first: $first, topic: $topic, postedAfter: $postedAfter, order: $order) {
    totalCount
    edges {
      node {
        name votesCount createdAt
      }
    }
  }
}
"""


async def main():
    if not settings.producthunt_token:
        print("❌ PRODUCTHUNT_TOKEN not set")
        sys.exit(1)

    headers = {
        "Authorization": f"Bearer {settings.producthunt_token}",
        "Content-Type": "application/json",
    }

    from datetime import datetime, timezone, timedelta
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")

    async with httpx.AsyncClient(timeout=30.0) as client:
        print(f"{'Topic':<25} {'Name':<25} {'Total Posts':>12} {'7d Posts':>10} {'7d Avg Votes':>13}")
        print("-" * 90)

        for slug in CANDIDATE_TOPICS:
            # Get topic info
            r1 = await client.post(PH_API_URL, headers=headers, json={
                "query": TOPIC_INFO_QUERY,
                "variables": {"slug": slug},
            })
            info = r1.json().get("data", {}).get("topic")
            if not info:
                print(f"{slug:<25} {'NOT FOUND':<25}")
                await asyncio.sleep(0.3)
                continue

            # Get recent posts (7 days)
            r2 = await client.post(PH_API_URL, headers=headers, json={
                "query": TOPIC_RECENT_QUERY,
                "variables": {
                    "first": 20,
                    "topic": slug,
                    "postedAfter": week_ago,
                    "order": "VOTES",
                },
            })
            posts_data = r2.json().get("data", {}).get("posts", {})
            edges = posts_data.get("edges", [])
            recent_count = len(edges)
            avg_votes = 0
            if edges:
                votes = [e["node"]["votesCount"] for e in edges]
                avg_votes = sum(votes) / len(votes)

            print(f"{slug:<25} {info['name']:<25} {info.get('postsCount', '?'):>12} {recent_count:>10} {avg_votes:>13.0f}")
            await asyncio.sleep(0.3)


if __name__ == "__main__":
    asyncio.run(main())
