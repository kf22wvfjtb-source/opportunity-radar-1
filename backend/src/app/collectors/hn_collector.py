import asyncio
import logging
import time

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

HN_API_BASE = "https://hacker-news.firebaseio.com/v0"
ALGOLIA_SEARCH_URL = "https://hn.algolia.com/api/v1/search_by_date"


class HNCollector(BaseCollector):
    def __init__(self, keyword_filter: KeywordFilter):
        self._filter = keyword_filter
        self._seen_ids: set[int] = set()  # cross-source dedup within one pipeline run

    # ── Shared helpers ────────────────────────────────────────────────────

    async def _fetch_item(
        self, client: httpx.AsyncClient, item_id: int
    ) -> dict | None:
        """Fetch a single HN item by ID."""
        try:
            resp = await client.get(f"{HN_API_BASE}/item/{item_id}.json")
            resp.raise_for_status()
            return resp.json()
        except (httpx.HTTPError, Exception) as e:
            logger.debug(f"Failed to fetch HN item {item_id}: {e}")
            return None

    async def _fetch_comments(
        self, client: httpx.AsyncClient, story: dict, limit: int = 10
    ) -> list[dict]:
        """Fetch top comments for a story."""
        kid_ids = story.get("kids", [])[:limit]
        if not kid_ids:
            return []

        semaphore = asyncio.Semaphore(10)

        async def _fetch_with_sem(kid_id: int) -> dict | None:
            async with semaphore:
                return await self._fetch_item(client, kid_id)

        items = await asyncio.gather(*[_fetch_with_sem(kid) for kid in kid_ids])
        comments = []
        for item in items:
            if item and item.get("type") == "comment" and not item.get("deleted"):
                comments.append(
                    {
                        "author": item.get("by", "[deleted]"),
                        "body": item.get("text", ""),
                        "score": 0,  # HN comments don't have visible scores
                    }
                )
        return comments

    def _story_to_post(
        self,
        story: dict,
        community: str,
        comments: list[dict],
    ) -> CollectedPost:
        """Convert a Firebase-format story dict + comments into a CollectedPost."""
        title = story.get("title", "")
        text = story.get("text", "")
        url = story.get("url", "")
        return CollectedPost(
            source="hn",
            source_id=f"hn_{story['id']}",
            community=community,
            language="en",
            title=title,
            content=text,
            top_comments=comments,
            url=url or f"https://news.ycombinator.com/item?id={story['id']}",
            score=story.get("score", 0),
            num_comments=story.get("descendants", 0),
            author=story.get("by", "[deleted]"),
            posted_at=float(story.get("time", time.time())),
        )

    # ── Routing ───────────────────────────────────────────────────────────

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Route to Firebase or Algolia based on identifier prefix."""
        if source_config["identifier"].startswith("search:"):
            return await self._collect_algolia(source_config)
        else:
            return await self._collect_firebase(source_config)

    # ── Firebase mode ─────────────────────────────────────────────────────

    async def _fetch_story_ids(
        self, client: httpx.AsyncClient, endpoint: str, limit: int
    ) -> list[int]:
        """Fetch story IDs from a HN endpoint (topstories, askstories, etc.)."""
        try:
            resp = await client.get(f"{HN_API_BASE}/{endpoint}.json")
            resp.raise_for_status()
            ids = resp.json()
            return ids[:limit] if ids else []
        except (httpx.HTTPError, Exception) as e:
            logger.error(f"Failed to fetch HN {endpoint}: {e}")
            return []

    async def _collect_firebase(self, source_config: dict) -> list[CollectedPost]:
        """Collect from Firebase API with quality filters."""
        endpoint = source_config["identifier"]
        limit = source_config.get("hot_limit", 50)
        min_score = source_config.get("min_score", 0)
        max_age_hours = source_config.get("max_age_hours", 0)
        comment_limit = source_config.get("comment_limit", 10)
        now = time.time()

        async with httpx.AsyncClient(timeout=30.0) as client:
            story_ids = await self._fetch_story_ids(client, endpoint, limit)
            if not story_ids:
                return []

            logger.info(f"Fetching {len(story_ids)} stories from HN/{endpoint}")

            # Fetch stories with concurrency control
            semaphore = asyncio.Semaphore(10)

            async def _fetch_story(story_id: int) -> dict | None:
                async with semaphore:
                    return await self._fetch_item(client, story_id)

            stories = await asyncio.gather(
                *[_fetch_story(sid) for sid in story_ids]
            )

            results = []
            filtered_count = 0
            for story in stories:
                if not story or story.get("type") != "story":
                    continue

                # Quality filter: min_score
                if min_score and story.get("score", 0) < min_score:
                    filtered_count += 1
                    continue

                # Quality filter: max_age_hours
                if max_age_hours:
                    age_hours = (now - story.get("time", now)) / 3600
                    if age_hours > max_age_hours:
                        filtered_count += 1
                        continue

                title = story.get("title", "")
                text = story.get("text", "")

                # Apply keyword filter
                filter_text = f"{title} {text}"
                if not self._filter.should_keep(filter_text):
                    continue

                # Cross-source dedup (skip if already collected by another HN source)
                story_id = story["id"]
                if story_id in self._seen_ids:
                    continue
                self._seen_ids.add(story_id)

                # Fetch comments only for stories that passed all filters
                comments = await self._fetch_comments(client, story, limit=comment_limit)
                results.append(self._story_to_post(story, endpoint, comments))

            logger.info(
                f"HN/{endpoint}: {len(results)} posts collected "
                f"({filtered_count} filtered by quality, "
                f"out of {len([s for s in stories if s])})"
            )
            return results

    # ── Algolia mode ──────────────────────────────────────────────────────

    async def _algolia_search(
        self,
        client: httpx.AsyncClient,
        query: str,
        min_points: int,
        cutoff_ts: int,
        hits_per_page: int = 50,
    ) -> list[dict]:
        """Execute a single Algolia search query. Returns list of hit dicts."""
        params = {
            "query": query,
            "tags": "story",
            "numericFilters": f"points>={min_points},created_at_i>={cutoff_ts}",
            "hitsPerPage": hits_per_page,
        }
        try:
            resp = await client.get(ALGOLIA_SEARCH_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
            return data.get("hits", [])
        except (httpx.HTTPError, Exception) as e:
            logger.warning(f"Algolia search failed for '{query}': {e}")
            return []

    @staticmethod
    def _algolia_hit_to_story_dict(hit: dict) -> dict:
        """Map Algolia hit fields to Firebase-compatible story dict."""
        return {
            "id": int(hit["objectID"]),
            "type": "story",
            "title": hit.get("title", ""),
            "text": hit.get("story_text") or "",
            "url": hit.get("url") or "",
            "score": hit.get("points", 0),
            "descendants": hit.get("num_comments", 0),
            "by": hit.get("author", "[deleted]"),
            "time": hit.get("created_at_i", int(time.time())),
            "kids": [],  # Algolia doesn't return kids; we'll fetch via Firebase
        }

    async def _collect_algolia(self, source_config: dict) -> list[CollectedPost]:
        """Collect via Algolia search + Firebase comments."""
        search_queries = source_config.get("search_queries", [])
        if not search_queries:
            logger.warning("Algolia mode: no search_queries configured, skipping")
            return []

        community = source_config["identifier"]  # e.g. "search:pain_points"
        hot_limit = source_config.get("hot_limit", 50)
        min_points = source_config.get("algolia_min_points", 3)
        max_age_hours = source_config.get("algolia_max_age_hours", 24)
        comment_limit = source_config.get("comment_limit", 5)
        cutoff_ts = int(time.time() - max_age_hours * 3600)
        hits_per_query = max(hot_limit // max(len(search_queries), 1), 10)

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Run all keyword queries, dedup by objectID
                seen_ids: set[str] = set()
                unique_stories: list[dict] = []

                for query in search_queries:
                    hits = await self._algolia_search(
                        client, query, min_points, cutoff_ts, hits_per_query
                    )
                    for hit in hits:
                        oid = hit.get("objectID")
                        if oid and oid not in seen_ids:
                            seen_ids.add(oid)
                            unique_stories.append(self._algolia_hit_to_story_dict(hit))

                # Cap total results
                unique_stories = unique_stories[:hot_limit]

                logger.info(
                    f"HN/Algolia {community}: {len(unique_stories)} unique stories "
                    f"from {len(search_queries)} queries"
                )

                # Fetch comments from Firebase for each story
                results = []
                for story in unique_stories:
                    # Cross-source dedup (skip if already collected by Firebase sources)
                    story_id = story["id"]
                    if story_id in self._seen_ids:
                        continue
                    self._seen_ids.add(story_id)

                    # Re-fetch from Firebase to get kids list for comments
                    firebase_story = await self._fetch_item(client, story["id"])
                    if firebase_story and firebase_story.get("kids"):
                        comments = await self._fetch_comments(
                            client, firebase_story, limit=comment_limit
                        )
                    else:
                        comments = []

                    results.append(self._story_to_post(story, community, comments))

                logger.info(
                    f"HN/Algolia {community}: {len(results)} posts collected"
                )
                return results
        except Exception as e:
            logger.error(f"HN Algolia collection failed for {community}: {e}")
            return []
