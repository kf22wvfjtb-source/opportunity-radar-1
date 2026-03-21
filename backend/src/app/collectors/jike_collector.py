import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

JIKE_API_BASE = "https://api.ruguoapp.com"
TOKEN_CACHE_PATH = Path(__file__).resolve().parents[3] / ".jike_tokens.json"


class JikeCollector(BaseCollector):
    """Collector for Jike (即刻) — a Chinese social platform.

    Supports two collection modes via source_config["identifier"]:
      - Topic ID (e.g. "553870e8e4b0cafb0a1bef68") → topic feed
      - "search:<keyword>" (e.g. "search:效率工具") → search

    source_config options:
      - hot_limit: max posts to fetch (default 30)
      - max_age_hours: discard posts older than this (default 168 = 7 days, 0 = disabled)
      - max_comments: max comments to fetch per post (default 10)
    """

    def __init__(
        self,
        refresh_token: str,
        keyword_filter: KeywordFilter | None = None,
    ):
        self._refresh_token = refresh_token
        self._access_token = ""
        self._filter = keyword_filter
        self._load_cached_tokens()

    # ── Token management ──────────────────────────────────────

    def _load_cached_tokens(self) -> None:
        try:
            if TOKEN_CACHE_PATH.exists():
                data = json.loads(TOKEN_CACHE_PATH.read_text())
                self._access_token = data.get("access_token", "")
                if data.get("refresh_token"):
                    self._refresh_token = data["refresh_token"]
        except (json.JSONDecodeError, OSError) as e:
            logger.debug(f"Could not load cached Jike tokens: {e}")

    def _save_cached_tokens(self) -> None:
        try:
            TOKEN_CACHE_PATH.write_text(
                json.dumps(
                    {
                        "access_token": self._access_token,
                        "refresh_token": self._refresh_token,
                    }
                )
            )
        except OSError as e:
            logger.warning(f"Could not save Jike tokens: {e}")

    async def _refresh_tokens(self, client: httpx.AsyncClient) -> bool:
        if not self._refresh_token:
            return False
        try:
            resp = await client.post(
                f"{JIKE_API_BASE}/1.0/app_auth_tokens.refresh",
                headers={"x-jike-refresh-token": self._refresh_token},
                json={},
            )
            resp.raise_for_status()
            data = resp.json()
            self._access_token = data.get("x-jike-access-token", "")
            self._refresh_token = data.get("x-jike-refresh-token", self._refresh_token)
            self._save_cached_tokens()
            logger.info("Jike tokens refreshed successfully")
            return True
        except (httpx.HTTPError, Exception) as e:
            logger.error(f"Failed to refresh Jike tokens: {e}")
            return False

    def _auth_headers(self) -> dict[str, str]:
        return {
            "x-jike-access-token": self._access_token,
            "User-Agent": "OpportunityRadar/0.1",
        }

    async def _request_with_retry(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        **kwargs: object,
    ) -> httpx.Response | None:
        """Make an authenticated request; handles 401 (token refresh) and 429 (rate limit)."""
        kwargs.setdefault("headers", self._auth_headers())
        for attempt in range(3):
            try:
                resp = await client.request(method, url, **kwargs)
                if resp.status_code == 401 and attempt == 0:
                    if await self._refresh_tokens(client):
                        kwargs["headers"] = self._auth_headers()
                        continue
                    else:
                        return None
                if resp.status_code == 429:
                    wait = min(int(resp.headers.get("Retry-After", 10 * (attempt + 1))), 60)
                    logger.warning(f"Jike 429 on {url.split('/')[-1]}, retry {attempt + 1} in {wait}s")
                    await asyncio.sleep(wait)
                    continue
                resp.raise_for_status()
                return resp
            except (httpx.HTTPError, Exception) as e:
                if attempt < 2:
                    await asyncio.sleep(3)
                    continue
                logger.error(f"Jike API request failed: {method} {url}: {e}")
                return None
        return None

    # ── Data fetching ─────────────────────────────────────────

    async def _fetch_topic_feed(
        self, client: httpx.AsyncClient, topic_id: str, limit: int
    ) -> list[dict]:
        """Fetch posts from a Jike topic feed with cursor pagination."""
        all_posts: list[dict] = []
        max_pages = 3
        load_more_key = None
        per_page = min(limit, 50)

        for page in range(max_pages):
            body: dict = {"topicId": topic_id, "limit": per_page}
            if load_more_key:
                body["loadMoreKey"] = load_more_key

            resp = await self._request_with_retry(
                client, "POST",
                f"{JIKE_API_BASE}/1.0/topicFeed/list",
                json=body,
            )
            if not resp:
                break

            data = resp.json()
            posts = data.get("data", [])
            if not posts:
                break

            all_posts.extend(posts)
            if len(all_posts) >= limit:
                break

            load_more_key = data.get("loadMoreKey")
            if not load_more_key:
                break

            await asyncio.sleep(0.5)

        return all_posts[:limit]

    async def _fetch_search(
        self, client: httpx.AsyncClient, keyword: str, limit: int
    ) -> list[dict]:
        """Fetch posts from Jike search with cursor pagination."""
        all_items: list[dict] = []
        max_pages = 3
        load_more_key = None
        per_page = min(limit, 50)

        for page in range(max_pages):
            body: dict = {"keywords": keyword, "limit": per_page, "type": "ALL"}
            if load_more_key:
                body["loadMoreKey"] = load_more_key

            resp = await self._request_with_retry(
                client, "POST",
                f"{JIKE_API_BASE}/1.0/search/integrate",
                json=body,
            )
            if not resp:
                break

            data = resp.json()
            raw = data.get("data", {})
            if isinstance(raw, dict):
                items = raw.get("items", [])
            elif isinstance(raw, list):
                items = raw
            else:
                break

            if not items:
                break

            # Only keep actual posts (not topics, users, section headers, etc.)
            posts = [i for i in items if i.get("type") == "ORIGINAL_POST"]
            all_items.extend(posts)
            if len(all_items) >= limit:
                break

            load_more_key = data.get("loadMoreKey")
            if not load_more_key:
                break

            await asyncio.sleep(0.5)

        return all_items[:limit]

    async def _fetch_comments(
        self,
        client: httpx.AsyncClient,
        post_id: str,
        max_comments: int,
        sem: asyncio.Semaphore,
    ) -> list[dict]:
        """Fetch top-level comments for a post."""
        async with sem:
            try:
                resp = await self._request_with_retry(
                    client, "POST",
                    f"{JIKE_API_BASE}/1.0/comments/listPrimary",
                    json={
                        "targetId": post_id,
                        "targetType": "ORIGINAL_POST",
                        "limit": max_comments,
                    },
                )
                if not resp:
                    return []

                data = resp.json()
                raw_comments = data.get("data", [])
                if not isinstance(raw_comments, list):
                    return []

                comments = []
                for c in raw_comments:
                    body = c.get("content", "")
                    if not body:
                        continue
                    user = c.get("user") or {}
                    comments.append({
                        "author": user.get("screenName", ""),
                        "body": body[:500],
                        "score": c.get("likeCount", 0),
                    })
                return comments
            except Exception as e:
                logger.debug(f"Jike comments fetch failed for {post_id}: {e}")
                return []
            finally:
                await asyncio.sleep(0.8)

    # ── Post normalization ────────────────────────────────────

    @staticmethod
    def _parse_timestamp(iso_str: str | None) -> float:
        if not iso_str:
            return time.time()
        try:
            dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
            return dt.timestamp()
        except (ValueError, TypeError):
            return time.time()

    def _normalize_post(
        self, raw: dict, community: str, comments: list[dict] | None = None
    ) -> CollectedPost | None:
        """Convert a raw Jike API post into a CollectedPost."""
        post_id = raw.get("id")
        if not post_id:
            return None

        content = raw.get("content", "")

        # Extract URL from linkInfo if present
        link_info = raw.get("linkInfo")
        if link_info and isinstance(link_info, dict):
            url = link_info.get("linkUrl", f"https://m.okjike.com/originalPosts/{post_id}")
        else:
            url = f"https://m.okjike.com/originalPosts/{post_id}"

        # Jike posts are microblog-style — use first line truncated as title
        first_line = content.split("\n")[0] if content else ""
        title = first_line[:100]

        user = raw.get("user") or {}
        author = user.get("screenName", "")

        return CollectedPost(
            source="jike",
            source_id=f"jike_{post_id}",
            community=community,
            language="zh",
            title=title,
            content=content,
            top_comments=comments or [],
            url=url,
            score=raw.get("likeCount", 0),
            num_comments=raw.get("commentCount", 0),
            author=author,
            posted_at=self._parse_timestamp(raw.get("createdAt")),
        )

    # ── Main collection ───────────────────────────────────────

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect posts from Jike.

        source_config expects:
            identifier: topic ID or "search:<keyword>"
            hot_limit: number of posts to fetch (default 30)
            max_age_hours: discard posts older than this (default 168, 0 = disabled)
            max_comments: max comments per post (default 10)
        """
        if not self._refresh_token:
            logger.warning("No Jike refresh token — skipping collection")
            return []

        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 30)
        max_age_hours = source_config.get("max_age_hours", 168)
        max_comments = source_config.get("max_comments", 10)

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Ensure we have an access token
            if not self._access_token:
                if not await self._refresh_tokens(client):
                    return []

            # Phase 1: Fetch raw posts
            if identifier.startswith("search:"):
                keyword = identifier[len("search:"):]
                community = f"jike/search:{keyword}"
                raw_posts = await self._fetch_search(client, keyword, limit)
            else:
                community = f"jike/topic:{identifier}"
                raw_posts = await self._fetch_topic_feed(client, identifier, limit)

            # Phase 2: Filter — timeliness + keywords (before comment fetch)
            now = time.time()
            age_cutoff = now - max_age_hours * 3600 if max_age_hours else 0
            filtered: list[dict] = []
            skipped_old = 0

            for raw in raw_posts:
                posted_at = self._parse_timestamp(raw.get("createdAt"))
                if age_cutoff and posted_at < age_cutoff:
                    skipped_old += 1
                    continue

                content = raw.get("content", "")
                first_line = (content.split("\n")[0] if content else "")[:100]
                if self._filter and not self._filter.should_keep(
                    f"{first_line} {content}"
                ):
                    continue

                filtered.append(raw)

            if skipped_old:
                logger.info(
                    f"Jike/{identifier}: skipped {skipped_old} posts older than {max_age_hours}h"
                )

            # Phase 3: Fetch comments concurrently for posts that have them
            min_comments_to_fetch = source_config.get("min_comments_to_fetch", 3)
            sem = asyncio.Semaphore(2)
            comment_map: dict[str, list[dict]] = {}

            async def fetch_for(post_id: str) -> None:
                comment_map[post_id] = await self._fetch_comments(
                    client, post_id, max_comments, sem,
                )

            tasks = []
            for raw in filtered:
                pid = raw.get("id", "")
                if pid and raw.get("commentCount", 0) >= min_comments_to_fetch:
                    tasks.append(fetch_for(pid))
            if tasks:
                await asyncio.gather(*tasks)

            logger.info(
                f"Jike/{identifier}: fetched comments for {len(comment_map)} posts"
            )

        # Phase 4: Build CollectedPost objects
        results: list[CollectedPost] = []
        for raw in filtered:
            pid = raw.get("id", "")
            post = self._normalize_post(raw, community, comment_map.get(pid))
            if post:
                results.append(post)

        logger.info(
            f"Jike/{identifier}: {len(results)} posts collected "
            f"(raw={len(raw_posts)}, after_filter={len(filtered)})"
        )
        return results
