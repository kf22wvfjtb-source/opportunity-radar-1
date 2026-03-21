import asyncio
import logging
import time
from datetime import datetime

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

LOBSTERS_BASE = "https://lobste.rs"


class LobstersCollector(BaseCollector):
    """Collects stories and comments from Lobsters (lobste.rs).

    source_config keys:
        identifier:  "hottest" | "newest" | tag name (e.g. "ask", "devops")
        hot_limit:   max stories to return (default 50)
        pages:       number of list pages to fetch (default 1, 25 stories/page)
        min_score:   minimum story score to include (default 0)
        max_age_hours: exclude stories older than N hours (default 0 = no limit)
        max_comments_per_story: top N comments by score (default 15)
        min_comment_score: minimum comment score to include (default 1)
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _build_url(self, identifier: str) -> str:
        if identifier in ("hottest", "newest"):
            return f"{LOBSTERS_BASE}/{identifier}.json"
        return f"{LOBSTERS_BASE}/t/{identifier}.json"

    def _extract_comments(
        self, comments: list[dict], max_comments: int, min_score: int
    ) -> list[dict]:
        """Extract top-level, non-deleted comments sorted by score."""
        filtered = [
            c for c in comments
            if not c.get("is_deleted")
            and not c.get("is_moderated")
            and c.get("depth", 0) == 0
            and c.get("score", 0) >= min_score
        ]
        filtered.sort(key=lambda c: c.get("score", 0), reverse=True)
        return [
            {
                "author": c.get("commenting_user", ""),
                "body": c.get("comment_plain", ""),
                "score": c.get("score", 0),
            }
            for c in filtered[:max_comments]
        ]

    async def _fetch_detail(
        self, client: httpx.AsyncClient, short_id: str
    ) -> dict | None:
        """Fetch story detail with comments from /s/{short_id}.json.

        Retries up to 2 times on 429 with exponential backoff (10s, 20s).
        """
        url = f"{LOBSTERS_BASE}/s/{short_id}.json"
        headers = {"User-Agent": "OpportunityRadar/0.1"}
        for attempt in range(3):
            try:
                resp = await client.get(url, headers=headers)
                if resp.status_code == 429 and attempt < 2:
                    wait = 10 * (attempt + 1)
                    logger.debug(
                        f"Lobsters 429 for {short_id}, "
                        f"retry {attempt + 1} in {wait}s"
                    )
                    await asyncio.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp.json()
            except Exception as e:
                if attempt < 2:
                    await asyncio.sleep(5)
                    continue
                logger.warning(
                    f"Lobsters detail fetch failed for {short_id}: {e}"
                )
                return None
        return None

    async def _fetch_list_page(
        self, client: httpx.AsyncClient, url: str, page: int
    ) -> list[dict] | None:
        """Fetch a list page with 429 retry (up to 2 retries, 15s/30s backoff)."""
        headers = {"User-Agent": "OpportunityRadar/0.1"}
        for attempt in range(3):
            try:
                resp = await client.get(
                    url, params={"page": page}, headers=headers,
                )
                if resp.status_code == 429 and attempt < 2:
                    wait = 15 * (attempt + 1)
                    logger.warning(
                        f"Lobsters list 429, retry {attempt + 1} in {wait}s"
                    )
                    await asyncio.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp.json()
            except Exception as e:
                if attempt < 2:
                    await asyncio.sleep(5)
                    continue
                logger.warning(f"Lobsters list page {page} failed: {e}")
                return None
        return None

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 50)
        pages = source_config.get("pages", 1)
        min_score = source_config.get("min_score", 0)
        max_age_hours = source_config.get("max_age_hours", 0)
        max_comments = source_config.get("max_comments_per_story", 15)
        min_comment_score = source_config.get("min_comment_score", 1)
        min_comments_for_detail = source_config.get("min_comments_for_detail", 3)

        base_url = self._build_url(identifier)
        all_stories: list[dict] = []
        now = time.time()

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # ── Phase 1: Fetch list pages ─────────────────────────────
                for page in range(1, pages + 1):
                    stories = await self._fetch_list_page(client, base_url, page)
                    if not stories:
                        break
                    all_stories.extend(stories)
                    if len(all_stories) >= limit:
                        break
                    if page < pages:
                        await asyncio.sleep(2.0)

                all_stories = all_stories[:limit]

                # ── Phase 2: Pre-filter candidates ────────────────────────
                candidates: list[dict] = []
                for story in all_stories:
                    if story.get("score", 0) < min_score:
                        continue

                    # Age filter
                    if max_age_hours:
                        try:
                            posted_at = datetime.fromisoformat(
                                story["created_at"]
                            ).timestamp()
                            age_hours = (now - posted_at) / 3600
                            if age_hours > max_age_hours:
                                continue
                        except (ValueError, KeyError):
                            pass

                    title = story.get("title", "")
                    description = story.get("description", "")
                    filter_text = f"{title} {description}"

                    if self._filter and not self._filter.should_keep(filter_text):
                        continue

                    candidates.append(story)

                # ── Phase 3: Sequential detail fetch with rate limiting ────
                # Lobsters is a small community site that rate-limits
                # aggressively. Fetch details one at a time with a delay.
                # Skip stories with few comments — not worth the API cost.
                detail_results: list[dict | None] = []
                fetch_count = 0
                for story in candidates:
                    if story.get("comment_count", 0) < min_comments_for_detail:
                        detail_results.append(None)
                        continue
                    if fetch_count > 0:
                        await asyncio.sleep(2.5)
                    detail = await self._fetch_detail(
                        client, story["short_id"]
                    )
                    detail_results.append(detail)
                    fetch_count += 1

                # ── Phase 4: Build CollectedPost objects ──────────────────
                results: list[CollectedPost] = []
                for story, detail in zip(candidates, detail_results):
                    tags = story.get("tags", [])

                    # Get comments from detail endpoint (or empty if fetch failed)
                    raw_comments = detail.get("comments", []) if detail else []
                    comments = self._extract_comments(
                        raw_comments, max_comments, min_comment_score
                    )

                    try:
                        posted_at = datetime.fromisoformat(
                            story["created_at"]
                        ).timestamp()
                    except (ValueError, KeyError):
                        posted_at = 0.0

                    author = str(story.get("submitter_user", ""))

                    # Compose content: use description if available,
                    # otherwise synthesize from top comments for link posts
                    content = story.get("description", "") or ""
                    if not content.strip() and comments:
                        content = " | ".join(
                            c["body"][:300] for c in comments[:3] if c.get("body")
                        )
                        if len(content) > 3000:
                            content = content[:3000]

                    results.append(
                        CollectedPost(
                            source="lobsters",
                            source_id=f"lobsters_{story['short_id']}",
                            community=",".join(tags),
                            language="en",
                            title=story.get("title", ""),
                            content=content,
                            top_comments=comments,
                            url=story.get(
                                "comments_url",
                                story.get("short_id_url", ""),
                            ),
                            score=story.get("score", 0),
                            num_comments=story.get("comment_count", 0),
                            author=author,
                            posted_at=posted_at,
                            metadata_extra={
                                "tags": tags,
                                "flags": story.get("flags", 0),
                            },
                        )
                    )

        except Exception as e:
            logger.error(f"Lobsters/{identifier}: fetch failed: {e}")
            return []

        logger.info(
            f"Lobsters/{identifier}: {len(results)} stories collected "
            f"(out of {len(all_stories)} fetched, "
            f"{len(candidates)} passed pre-filter)"
        )
        return results
