import asyncio
import logging
import time

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

REDDIT_BASE = "https://www.reddit.com"
LISTING_DELAY = 6.5  # seconds between listing requests (~10 req/min limit)
COMMENT_DELAY = 1.0  # shorter delay for comment fetches (less rate-limit sensitive)
DEFAULT_MAX_AGE_HOURS = 48
DEFAULT_COMMENT_LIMIT = 5

MAX_CONCURRENT_SUBS = 5  # max subreddits collected in parallel (avoid 429)
MAX_RETRIES = 3  # retry attempts on 429
RETRY_BASE_DELAY = 10  # seconds; doubles each retry


class RedditCollector(BaseCollector):
    """Collects posts and comments from Reddit via public JSON endpoints.

    No API key required. Uses https://www.reddit.com/r/{sub}.json endpoints.

    source_config keys:
        identifier:    subreddit name (e.g. "SaaS", "selfhosted")
        hot_limit:     max posts from hot listing (default 50)
        new_limit:     max posts from new listing (default 30)
        min_score:     minimum post score to include (default 2)
        max_age_hours: max post age in hours (default 48)
        comment_limit: max comments per post (default 5)
    """

    _semaphore: asyncio.Semaphore | None = None

    def __init__(self, keyword_filter: KeywordFilter):
        self._filter = keyword_filter

    @classmethod
    def _get_semaphore(cls) -> asyncio.Semaphore:
        """Lazy-init class-level semaphore (must be created inside event loop)."""
        if cls._semaphore is None:
            cls._semaphore = asyncio.Semaphore(MAX_CONCURRENT_SUBS)
        return cls._semaphore

    async def _request_with_retry(
        self,
        client: httpx.AsyncClient,
        url: str,
        params: dict | None = None,
    ) -> httpx.Response | None:
        """Send GET request with exponential backoff retry on 429."""
        for attempt in range(MAX_RETRIES + 1):
            try:
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                return resp
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429 and attempt < MAX_RETRIES:
                    delay = RETRY_BASE_DELAY * (2 ** attempt)
                    logger.warning(
                        f"Reddit 429 for {url}, retry {attempt + 1}/{MAX_RETRIES} after {delay}s"
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.warning(f"Reddit request failed: {url}: {e}")
                return None
            except Exception as e:
                logger.warning(f"Reddit request failed: {url}: {e}")
                return None
        return None

    async def _fetch_listing(
        self,
        client: httpx.AsyncClient,
        subreddit: str,
        sort: str,
        limit: int,
    ) -> list[dict]:
        """Fetch a subreddit listing (hot/new). Returns list of post data dicts."""
        url = f"{REDDIT_BASE}/r/{subreddit}/{sort}.json"
        resp = await self._request_with_retry(client, url, params={"limit": min(limit, 100)})
        if resp is None:
            return []
        try:
            data = resp.json()
            children = data.get("data", {}).get("children", [])
            return [child["data"] for child in children if child.get("kind") == "t3"]
        except Exception as e:
            logger.warning(f"Reddit r/{subreddit}/{sort}: parse failed: {e}")
            return []

    async def _fetch_comments(
        self,
        client: httpx.AsyncClient,
        subreddit: str,
        post_id: str,
        limit: int = 5,
    ) -> list[dict]:
        """Fetch top comments for a post via its JSON endpoint."""
        url = f"{REDDIT_BASE}/r/{subreddit}/comments/{post_id}.json"
        resp = await self._request_with_retry(
            client, url, params={"limit": limit, "sort": "top", "depth": 1}
        )
        if resp is None:
            return []
        try:
            data = resp.json()
            # Response is [post_listing, comments_listing]
            if not isinstance(data, list) or len(data) < 2:
                return []
            comment_children = data[1].get("data", {}).get("children", [])
            comments = []
            for child in comment_children:
                if child.get("kind") != "t1":
                    continue
                c = child["data"]
                author = c.get("author", "[deleted]")
                if author == "[deleted]" or author == "AutoModerator":
                    continue
                comments.append({
                    "author": author,
                    "body": c.get("body", ""),
                    "score": c.get("score", 0),
                })
            return comments[:limit]
        except Exception as e:
            logger.debug(f"Reddit comments r/{subreddit}/{post_id}: {e}")
            return []

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect posts and comments from a subreddit (rate-limit aware)."""
        async with self._get_semaphore():
            return await self._collect_impl(source_config)

    async def _collect_impl(self, source_config: dict) -> list[CollectedPost]:
        """Internal collection logic, called under semaphore."""
        subreddit = source_config["identifier"]
        hot_limit = source_config.get("hot_limit", 50)
        new_limit = source_config.get("new_limit", 30)
        min_score = source_config.get("min_score", 2)
        max_age_hours = source_config.get("max_age_hours", DEFAULT_MAX_AGE_HOURS)
        comment_limit = source_config.get("comment_limit", DEFAULT_COMMENT_LIMIT)
        now = time.time()
        age_cutoff = now - max_age_hours * 3600

        from app.config import settings
        proxy = settings.http_proxy or None
        async with httpx.AsyncClient(
            timeout=30.0,
            headers={"User-Agent": "OpportunityRadar/1.0"},
            follow_redirects=True,
            proxy=proxy,
        ) as client:
            # Fetch hot posts
            hot_posts = await self._fetch_listing(client, subreddit, "hot", hot_limit)
            await asyncio.sleep(LISTING_DELAY)

            # Fetch new posts
            new_posts = await self._fetch_listing(client, subreddit, "new", new_limit)

            # Merge and dedup
            seen_ids: set[str] = set()
            unique_posts: list[dict] = []
            for post in hot_posts + new_posts:
                pid = post.get("name", "")
                if pid and pid not in seen_ids:
                    seen_ids.add(pid)
                    unique_posts.append(post)

            # Filter
            filtered: list[dict] = []
            for post in unique_posts:
                # Skip stickied/pinned posts
                if post.get("stickied"):
                    continue

                # Timeliness filter
                created = post.get("created_utc", 0)
                if created < age_cutoff:
                    continue

                # Engagement filter
                if post.get("score", 0) < min_score:
                    continue

                # Keyword filter
                text = f"{post.get('title', '')} {post.get('selftext', '')}"
                if not self._filter.should_keep(text):
                    continue

                filtered.append(post)

            logger.info(
                f"Reddit r/{subreddit}: {len(filtered)} posts passed filters "
                f"(out of {len(unique_posts)} unique)"
            )

            # Fetch comments for filtered posts
            results: list[CollectedPost] = []
            for post in filtered:
                name = post.get("name", "")
                post_id = name.split("_", 1)[-1] if "_" in name else name

                if post_id:
                    await asyncio.sleep(COMMENT_DELAY)
                    comments = await self._fetch_comments(
                        client, subreddit, post_id, limit=comment_limit
                    )
                else:
                    comments = []

                results.append(
                    CollectedPost(
                        source="reddit",
                        source_id=post["name"],
                        community=subreddit,
                        language="en",
                        title=post.get("title", ""),
                        content=post.get("selftext", ""),
                        top_comments=comments,
                        url=f"https://www.reddit.com{post.get('permalink', '')}",
                        score=post.get("score", 0),
                        num_comments=post.get("num_comments", 0),
                        author=post.get("author", "[deleted]"),
                        posted_at=float(post.get("created_utc", 0)),
                        metadata_extra={
                            "upvote_ratio": post.get("upvote_ratio", 0),
                            "is_self": post.get("is_self", True),
                        },
                    )
                )

            logger.info(
                f"Reddit r/{subreddit}: {len(results)} posts collected with comments"
            )
            return results
