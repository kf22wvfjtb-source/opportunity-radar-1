import asyncio
import logging
import time
from datetime import datetime, timezone

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)


class LemmyCollector(BaseCollector):
    """Collector for Lemmy posts via public API.

    Lemmy is a federated Reddit alternative with active tech communities.
    No authentication required.

    source_config options:
        identifier:       "community:{name}" or "search:{query}"
        instance_url:     Lemmy instance base URL (default "https://lemmy.world")
        hot_limit:        number of posts to fetch (default 20, max 50)
        max_age_hours:    discard posts older than this (default 48, 0=no limit)
        min_score:        minimum score to keep (default 0)
        min_comments:     minimum comment count to keep (default 0)
        skip_featured:    skip pinned/featured posts (default true)
        comment_limit:    max comments to fetch per post (default 10)
        comment_threshold: min comments a post must have to fetch comments (default 5)
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    # ── Comment fetching ───────────────────────────────────────────────

    async def _fetch_comments(
        self,
        client: httpx.AsyncClient,
        instance_url: str,
        post_id: int,
        limit: int = 10,
    ) -> list[dict]:
        """Fetch top comments for a post via Lemmy API."""
        try:
            resp = await client.get(
                f"{instance_url}/api/v3/comment/list",
                params={
                    "post_id": post_id,
                    "sort": "Hot",
                    "limit": limit,
                    "max_depth": 1,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, Exception) as e:
            logger.debug(f"Failed to fetch comments for Lemmy post {post_id}: {e}")
            return []

        comments = []
        for item in data.get("comments", []):
            comment = item.get("comment", {})
            counts = item.get("counts", {})
            creator = item.get("creator", {})
            if comment.get("deleted") or comment.get("removed"):
                continue
            comments.append({
                "author": creator.get("name", "[deleted]"),
                "body": comment.get("content", ""),
                "score": counts.get("score", 0),
            })
        return comments

    # ── Main collect ───────────────────────────────────────────────────

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)
        instance_url = source_config.get("instance_url", "https://lemmy.world").rstrip("/")

        # Quality filter config
        max_age_hours = source_config.get("max_age_hours", 48)
        min_score = source_config.get("min_score", 0)
        min_comments = source_config.get("min_comments", 0)
        skip_featured = source_config.get("skip_featured", True)
        comment_limit = source_config.get("comment_limit", 10)
        comment_threshold = source_config.get("comment_threshold", 5)
        now = time.time()

        # Build request
        if identifier.startswith("community:"):
            community = identifier[len("community:"):]
            url = f"{instance_url}/api/v3/post/list"
            params = {
                "community_name": community,
                "sort": "Hot",
                "limit": min(limit, 50),
            }
        elif identifier.startswith("search:"):
            query = identifier[len("search:"):]
            url = f"{instance_url}/api/v3/search"
            params = {
                "q": query,
                "type_": "Posts",
                "sort": "Hot",
                "limit": min(limit, 50),
            }
        else:
            logger.warning(f"Unknown Lemmy identifier: {identifier}")
            return []

        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                resp = await client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()
            except (httpx.HTTPError, Exception) as e:
                logger.warning(f"Lemmy API error: {e}")
                return []

            raw_posts = data.get("posts", [])
            filtered_count = 0
            eligible: list[tuple[dict, float]] = []  # (item, posted_at)

            for item in raw_posts[:limit]:
                post = item.get("post", {})
                counts = item.get("counts", {})

                # Filter: pinned posts
                if skip_featured and (
                    post.get("featured_community") or post.get("featured_local")
                ):
                    filtered_count += 1
                    continue

                # Parse timestamp
                posted_at = now
                published = post.get("published", "")
                if published:
                    try:
                        dt = datetime.fromisoformat(published.replace("Z", "+00:00"))
                        posted_at = dt.timestamp()
                    except (ValueError, TypeError):
                        pass

                # Filter: max age
                if max_age_hours:
                    age_hours = (now - posted_at) / 3600
                    if age_hours > max_age_hours:
                        filtered_count += 1
                        continue

                # Filter: min score
                score = counts.get("score", 0)
                if min_score and score < min_score:
                    filtered_count += 1
                    continue

                # Filter: min comments
                num_comments = counts.get("comments", 0)
                if min_comments and num_comments < min_comments:
                    filtered_count += 1
                    continue

                # Filter: keyword
                title = post.get("name", "")
                body = post.get("body", "") or ""
                content = body or title
                if self._filter and not self._filter.should_keep(f"{title} {content}"):
                    continue

                eligible.append((item, posted_at))

            # Fetch comments for high-engagement posts (concurrent with semaphore)
            semaphore = asyncio.Semaphore(5)
            comment_map: dict[int, list[dict]] = {}

            async def _fetch_post_comments(post_id: int) -> None:
                async with semaphore:
                    comment_map[post_id] = await self._fetch_comments(
                        client, instance_url, post_id, comment_limit
                    )

            tasks = []
            for item, _ in eligible:
                post = item.get("post", {})
                counts = item.get("counts", {})
                post_id = post.get("id", 0)
                if counts.get("comments", 0) >= comment_threshold:
                    tasks.append(_fetch_post_comments(post_id))

            if tasks:
                await asyncio.gather(*tasks)

        # Build results
        results: list[CollectedPost] = []
        for item, posted_at in eligible:
            post = item.get("post", {})
            counts = item.get("counts", {})
            community_info = item.get("community", {})

            post_id = post.get("id", 0)
            title = post.get("name", "")
            body = post.get("body", "") or ""
            content = body or title
            community_name = community_info.get("name", "")
            post_url = post.get("ap_id", "") or f"{instance_url}/post/{post_id}"

            results.append(
                CollectedPost(
                    source="lemmy",
                    source_id=f"lemmy_{post_id}",
                    community=f"lemmy/{community_name}",
                    language="en",
                    title=title,
                    content=content,
                    top_comments=comment_map.get(post_id, []),
                    url=post_url,
                    score=counts.get("score", 0),
                    num_comments=counts.get("comments", 0),
                    author=item.get("creator", {}).get("name", ""),
                    posted_at=posted_at,
                    metadata_extra={
                        "instance": instance_url,
                        "external_url": post.get("url", ""),
                        "upvotes": counts.get("upvotes", 0),
                        "downvotes": counts.get("downvotes", 0),
                    },
                )
            )

        logger.info(
            f"Lemmy/{identifier}: {len(results)} posts collected "
            f"({filtered_count} filtered by quality, "
            f"out of {len(raw_posts[:limit])})"
        )
        return results
