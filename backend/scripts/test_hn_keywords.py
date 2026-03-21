"""Test each Algolia search keyword individually: hit count + sample titles.

Data-driven keyword evaluation — see which keywords produce signal vs noise.

Usage:
    cd backend && source .venv/bin/activate
    python scripts/test_hn_keywords.py
"""
import asyncio
import time

import httpx

ALGOLIA_URL = "https://hn.algolia.com/api/v1/search_by_date"

# All keywords from current seed.py, grouped by source
KEYWORD_GROUPS = {
    "pain_points": {
        "min_points": 5, "max_age_hours": 24,
        "queries": ["frustrated", "pain point", "tired of", "hate", "broken",
                     "terrible", "waste of time", "spent hours"],
    },
    "tool_requests": {
        "min_points": 3, "max_age_hours": 24,
        "queries": ["looking for a tool", "alternative to", "any recommendations",
                     "is there a", "wish there was", "someone should build"],
    },
    "willingness_to_pay": {
        "min_points": 3, "max_age_hours": 48,
        "queries": ["would pay for", "shut up and take my money", "business idea"],
    },
}

# Candidate new keywords to also test
CANDIDATES = {
    "candidates": {
        "min_points": 3, "max_age_hours": 24,
        "queries": [
            # More specific pain-point phrases
            "frustrated with", "fed up with", "hate using",
            "why is there no", "impossible to",
            # Tool-seeking phrases
            "need a tool", "better way to", "open source alternative",
            "recommend a", "best tool for", "anyone built",
            # Willingness to pay (broader window)
            "take my money", "willing to pay",
        ],
    },
}


async def test_keyword(client: httpx.AsyncClient, query: str, min_points: int, cutoff_ts: int) -> dict:
    params = {
        "query": query,
        "tags": "story",
        "numericFilters": f"points>={min_points},created_at_i>={cutoff_ts}",
        "hitsPerPage": 20,
    }
    try:
        resp = await client.get(ALGOLIA_URL, params=params)
        resp.raise_for_status()
        data = resp.json()
        hits = data.get("hits", [])
        nb_hits = data.get("nbHits", 0)  # total matches (not just this page)
        return {
            "total": nb_hits,
            "returned": len(hits),
            "titles": [(h.get("title", "?"), h.get("points", 0)) for h in hits],
        }
    except Exception as e:
        return {"total": 0, "returned": 0, "titles": [], "error": str(e)}


async def main():
    now = time.time()

    all_groups = {**KEYWORD_GROUPS, **CANDIDATES}

    async with httpx.AsyncClient(timeout=30.0) as client:
        for group_name, group in all_groups.items():
            min_points = group["min_points"]
            max_age_hours = group["max_age_hours"]
            cutoff_ts = int(now - max_age_hours * 3600)

            print(f"\n{'=' * 90}")
            print(f"  {group_name}  (min_points={min_points}, window={max_age_hours}h)")
            print(f"{'=' * 90}")

            for query in group["queries"]:
                result = await test_keyword(client, query, min_points, cutoff_ts)
                total = result["total"]
                returned = result["returned"]

                # Quality rating based on title inspection
                print(f"\n  \"{query}\"  →  {total} total hits ({returned} returned)")

                if returned == 0:
                    print(f"    (no results)")
                    continue

                for i, (title, pts) in enumerate(result["titles"][:8]):
                    title_short = title[:72] + "..." if len(title) > 72 else title
                    print(f"    {i+1}. ↑{pts:<4} {title_short}")
                if returned > 8:
                    print(f"    ... +{returned - 8} more")

    print(f"\n{'=' * 90}")
    print(f"  DONE")
    print(f"{'=' * 90}\n")


if __name__ == "__main__":
    asyncio.run(main())
