import asyncio
import logging
import time

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

V2EX_API_BASE = "https://www.v2ex.com/api/v2"


class V2EXCollector(BaseCollector):
    def __init__(self, token: str, keyword_filter: KeywordFilter):
        self._token = token
        self._filter = keyword_filter

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "User-Agent": "OpportunityRadar/0.1",
        }

    async def _fetch_topics(
        self, client: httpx.AsyncClient, endpoint: str, limit: int
    ) -> list[dict]:
        """Fetch topics from a V2EX node.

        Uses v2 API with token if available, falls back to v1 API (no auth).
        Also falls back to v1 when v2 returns 403 (some nodes are restricted).
        v1 returns ~10-20 topics per node (single page).
        """
        if self._token:
            topics = await self._fetch_topics_v2(client, endpoint, limit)
            if topics:
                return topics
            logger.info(f"V2EX v2 returned no data for {endpoint}, falling back to v1 API")
        return await self._fetch_topics_v1(client, endpoint, limit)

    async def _fetch_topics_v1(
        self, client: httpx.AsyncClient, node_name: str, limit: int
    ) -> list[dict]:
        """Fetch node topics via v1 API (no auth required)."""
        try:
            resp = await client.get(
                "https://www.v2ex.com/api/topics/show.json",
                params={"node_name": node_name},
                headers={"User-Agent": "OpportunityRadar/0.1"},
            )
            resp.raise_for_status()
            topics = resp.json()
            return topics[:limit]
        except (httpx.HTTPError, Exception) as e:
            logger.error(f"Failed to fetch V2EX v1 topics for node {node_name}: {e}")
            return []

    async def _fetch_topics_v2(
        self, client: httpx.AsyncClient, endpoint: str, limit: int
    ) -> list[dict]:
        """Fetch node topics via v2 API (requires token)."""
        all_topics: list[dict] = []
        max_pages = max((limit + 19) // 20, 3)  # 20 per page, at least 3 pages

        for page in range(1, max_pages + 1):
            try:
                resp = await client.get(
                    f"{V2EX_API_BASE}/nodes/{endpoint}/topics",
                    headers=self._headers(),
                    params={"p": page},
                )
                resp.raise_for_status()
                data = resp.json()
                topics = data.get("result", [])

                if not topics:
                    break

                all_topics.extend(topics)
                if len(all_topics) >= limit:
                    break

                if page < max_pages:
                    await asyncio.sleep(0.2)

            except (httpx.HTTPError, Exception) as e:
                logger.error(f"Failed to fetch V2EX topics for node {endpoint} page {page}: {e}")
                break

        return all_topics[:limit]

    async def _fetch_hot_topics(
        self, client: httpx.AsyncClient, limit: int
    ) -> list[dict]:
        """Fetch hot topics from V2EX."""
        try:
            # V2EX v1 hot endpoint (publicly accessible)
            resp = await client.get(
                "https://www.v2ex.com/api/topics/hot.json",
                headers={"User-Agent": "OpportunityRadar/0.1"},
            )
            resp.raise_for_status()
            topics = resp.json()
            return topics[:limit]
        except (httpx.HTTPError, Exception) as e:
            logger.error(f"Failed to fetch V2EX hot topics: {e}")
            return []

    async def _fetch_latest_topics(
        self, client: httpx.AsyncClient, limit: int
    ) -> list[dict]:
        """Fetch latest topics from V2EX."""
        try:
            resp = await client.get(
                "https://www.v2ex.com/api/topics/latest.json",
                headers={"User-Agent": "OpportunityRadar/0.1"},
            )
            resp.raise_for_status()
            topics = resp.json()
            return topics[:limit]
        except (httpx.HTTPError, Exception) as e:
            logger.error(f"Failed to fetch V2EX latest topics: {e}")
            return []

    async def _fetch_replies(
        self, client: httpx.AsyncClient, topic_id: int, limit: int = 10
    ) -> list[dict]:
        """Fetch replies for a topic."""
        try:
            resp = await client.get(
                f"{V2EX_API_BASE}/topics/{topic_id}/replies",
                headers=self._headers(),
                params={"p": 1},
            )
            resp.raise_for_status()
            data = resp.json()
            replies = data.get("result", [])[:limit]
            return [
                {
                    "author": r.get("member", {}).get("username", "[unknown]"),
                    "body": r.get("content", ""),
                    "score": 0,
                }
                for r in replies
            ]
        except (httpx.HTTPError, Exception) as e:
            logger.debug(f"Failed to fetch replies for V2EX topic {topic_id}: {e}")
            return []

    def _normalize_topic(self, topic: dict) -> dict:
        """Normalize topic data from different V2EX API versions."""
        # v1 and v2 APIs have slightly different field names
        return {
            "id": topic.get("id"),
            "title": topic.get("title", ""),
            "content": topic.get("content", "") or topic.get("content_rendered", ""),
            "url": topic.get("url", f"https://www.v2ex.com/t/{topic.get('id')}"),
            "node_name": (
                topic.get("node", {}).get("name", "")
                if isinstance(topic.get("node"), dict)
                else ""
            ),
            "replies": topic.get("replies", 0),
            "member": (
                topic.get("member", {}).get("username", "[unknown]")
                if isinstance(topic.get("member"), dict)
                else "[unknown]"
            ),
            "created": topic.get("created", time.time()),
        }

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect posts from V2EX.

        source_config expects:
            identifier: "hot", "latest", or a node name
            hot_limit: number of topics to fetch (default 30)
            max_age_hours: only keep posts newer than this (default 72)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 30)
        max_age_hours = source_config.get("max_age_hours", 72)

        from app.config import settings
        proxy = settings.http_proxy or None
        async with httpx.AsyncClient(timeout=30.0, proxy=proxy) as client:
            # Route to the right endpoint
            if identifier == "hot":
                raw_topics = await self._fetch_hot_topics(client, limit)
            elif identifier == "latest":
                raw_topics = await self._fetch_latest_topics(client, limit)
            else:
                raw_topics = await self._fetch_topics(client, identifier, limit)

            if not raw_topics:
                return []

            logger.info(f"Fetched {len(raw_topics)} topics from V2EX/{identifier}")

            # Filter topics (keyword + timeliness + content quality, CPU-only)
            cutoff = time.time() - max_age_hours * 3600
            min_replies_for_empty = source_config.get("min_replies_for_empty_content", 2)
            filtered_topics = []
            stale_count = 0
            empty_count = 0
            for raw_topic in raw_topics:
                topic = self._normalize_topic(raw_topic)
                if topic["created"] < cutoff:
                    stale_count += 1
                    continue
                # Skip title-only posts with low engagement — too little signal for LLM
                if not topic["content"].strip() and topic.get("replies", 0) < min_replies_for_empty:
                    empty_count += 1
                    continue
                filter_text = f"{topic['title']} {topic['content']}"
                if self._filter.should_keep(filter_text):
                    filtered_topics.append(topic)

            if stale_count or empty_count:
                logger.info(
                    f"V2EX/{identifier}: skipped {stale_count} stale, {empty_count} empty-content topics"
                )

            # Sort by reply count descending — replies are V2EX's only engagement signal
            filtered_topics.sort(key=lambda t: t.get("replies", 0), reverse=True)

            # Fetch replies concurrently with semaphore for rate limiting
            reply_semaphore = asyncio.Semaphore(5)

            async def _fetch_with_limit(topic_id: int) -> list[dict]:
                async with reply_semaphore:
                    replies = await self._fetch_replies(client, topic_id)
                    await asyncio.sleep(0.2)  # Rate limit courtesy
                    return replies

            # Only fetch replies for topics with enough discussion (saves API quota)
            min_replies_to_fetch = source_config.get("min_replies_to_fetch", 3)
            reply_tasks = []
            for topic in filtered_topics:
                if self._token and topic["id"] and topic.get("replies", 0) >= min_replies_to_fetch:
                    reply_tasks.append(_fetch_with_limit(topic["id"]))
                else:
                    async def _no_replies():
                        return []
                    reply_tasks.append(_no_replies())

            all_replies = await asyncio.gather(*reply_tasks) if reply_tasks else []

            results = []
            for topic, replies in zip(filtered_topics, all_replies):
                results.append(
                    CollectedPost(
                        source="v2ex",
                        source_id=f"v2ex_{topic['id']}",
                        community=topic["node_name"] or identifier,
                        language="zh",
                        title=topic["title"],
                        content=topic["content"],
                        top_comments=replies,
                        url=topic["url"],
                        score=topic["replies"],  # V2EX has no upvotes; use reply count as engagement signal
                        num_comments=topic["replies"],
                        author=topic["member"],
                        posted_at=float(topic["created"]),
                    )
                )

            logger.info(
                f"V2EX/{identifier}: {len(results)} topics passed keyword filter"
            )
            return results
