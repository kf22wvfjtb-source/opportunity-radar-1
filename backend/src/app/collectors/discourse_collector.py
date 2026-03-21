import asyncio
import logging
import re
import time
from datetime import datetime

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

MAX_BODY_LENGTH = 3000
MAX_COMMENT_LENGTH = 500


def _strip_html(html: str) -> str:
    if not html:
        return ""
    clean = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", clean).strip()


class DiscourseCollector(BaseCollector):
    """Generic collector for any Discourse-based forum via public JSON API.

    Two-phase collection:
      Phase 1 — Listing: fetch topic list, filter pinned/old/low-engagement
      Phase 2 — Detail:  fetch full body + top comments for engaged topics

    source_config keys:
        identifier:    "latest", "top", or "category:{slug}"
        instance_url:  base URL of the Discourse instance (required)
        hot_limit:     max topics to return (default 20)
        max_age_hours: exclude topics older than N hours (default 72)
        min_replies:   minimum reply_count to fetch detail (default 1)
        max_comments:  max comments to extract per topic (default 10)
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _build_listing_url(self, instance_url: str, identifier: str) -> tuple[str, dict]:
        if identifier == "latest":
            return f"{instance_url}/latest.json", {"order": "activity"}
        elif identifier == "top":
            return f"{instance_url}/top.json", {"period": "weekly"}
        elif identifier.startswith("category:"):
            slug = identifier[len("category:"):]
            return f"{instance_url}/c/{slug}.json", {}
        else:
            return "", {}

    def _instance_domain(self, instance_url: str) -> str:
        return instance_url.split("//")[1] if "//" in instance_url else instance_url

    async def _fetch_topic_detail(
        self,
        client: httpx.AsyncClient,
        instance_url: str,
        slug: str,
        topic_id: int,
        max_comments: int,
        sem: asyncio.Semaphore,
    ) -> tuple[str, list[dict]]:
        """Fetch full body and top comments for a single topic.

        Returns (body_text, comments_list).
        """
        async with sem:
            try:
                resp = await client.get(
                    f"{instance_url}/t/{slug}/{topic_id}.json",
                    headers={"User-Agent": "OpportunityRadar/0.1"},
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as e:
                logger.debug(f"Discourse detail fetch failed for topic {topic_id}: {e}")
                return "", []
            finally:
                await asyncio.sleep(0.5)

        posts = data.get("post_stream", {}).get("posts", [])
        if not posts:
            return "", []

        # First post = OP body
        op_cooked = posts[0].get("cooked", "")
        body = _strip_html(op_cooked)[:MAX_BODY_LENGTH]

        # Replies sorted by Discourse's internal score
        replies = [p for p in posts[1:] if not p.get("hidden") and not p.get("user_deleted")]
        replies.sort(key=lambda p: p.get("score", 0), reverse=True)

        comments = []
        for r in replies[:max_comments]:
            comment_body = _strip_html(r.get("cooked", ""))[:MAX_COMMENT_LENGTH]
            if not comment_body:
                continue
            likes = sum(
                a.get("count", 0)
                for a in r.get("actions_summary", [])
                if a.get("id") == 2  # like action
            )
            comments.append({
                "author": r.get("username", ""),
                "body": comment_body,
                "score": likes,
            })

        return body, comments

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        # Strip @domain suffix used for DB uniqueness (e.g. "latest@forum.obsidian.md" → "latest")
        if "@" in identifier:
            identifier = identifier.split("@")[0]
        instance_url = source_config.get("instance_url", "").rstrip("/")
        if not instance_url:
            logger.warning("Discourse: missing instance_url in config")
            return []

        limit = source_config.get("hot_limit", 20)
        max_age_hours = source_config.get("max_age_hours", 72)
        min_replies = source_config.get("min_replies", 1)
        max_comments = source_config.get("max_comments", 10)

        url, params = self._build_listing_url(instance_url, identifier)
        if not url:
            logger.warning(f"Unknown Discourse identifier: {identifier}")
            return []

        domain = self._instance_domain(instance_url)
        now = time.time()
        age_cutoff = now - max_age_hours * 3600

        # ── Phase 1: Fetch topic listing ─────────────────────────────
        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                resp = await client.get(
                    url, params=params,
                    headers={"User-Agent": "OpportunityRadar/0.1"},
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception as e:
                logger.warning(f"Discourse/{domain} listing error: {e}")
                return []

            topics = data.get("topic_list", {}).get("topics", [])
            users = {u.get("id"): u.get("username", "") for u in data.get("users", [])}

            # Filter: pinned, age, limit
            candidates = []
            skipped_pinned = 0
            skipped_old = 0

            for topic in topics:
                if topic.get("pinned", False) or topic.get("pinned_globally", False):
                    skipped_pinned += 1
                    continue

                created = topic.get("created_at", "")
                posted_at = now
                if created:
                    try:
                        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                        posted_at = dt.timestamp()
                    except (ValueError, TypeError):
                        pass

                if posted_at < age_cutoff:
                    skipped_old += 1
                    continue

                topic["_posted_at"] = posted_at
                candidates.append(topic)

                if len(candidates) >= limit:
                    break

            # ── Phase 2: Detail enrichment for engaged topics ────────
            sem = asyncio.Semaphore(3)
            enrichment_tasks = []
            enrichment_indices = []

            for i, topic in enumerate(candidates):
                if topic.get("reply_count", 0) >= min_replies:
                    slug = topic.get("slug", "")
                    tid = topic.get("id", 0)
                    enrichment_tasks.append(
                        self._fetch_topic_detail(client, instance_url, slug, tid, max_comments, sem)
                    )
                    enrichment_indices.append(i)

            enrichment_results = {}
            if enrichment_tasks:
                results = await asyncio.gather(*enrichment_tasks)
                for idx, (body, comments) in zip(enrichment_indices, results):
                    enrichment_results[idx] = (body, comments)

        # ── Phase 3: Build CollectedPost list ────────────────────────
        posts: list[CollectedPost] = []

        for i, topic in enumerate(candidates):
            title = topic.get("title", "")
            excerpt = topic.get("excerpt", "") or ""

            body, comments = enrichment_results.get(i, ("", []))
            content = body or excerpt or title

            if self._filter and not self._filter.should_keep(f"{title} {content}"):
                continue

            topic_id = topic.get("id", 0)
            slug = topic.get("slug", "")

            poster_id = (
                topic.get("posters", [{}])[0].get("user_id")
                if topic.get("posters")
                else None
            )
            author = users.get(poster_id, "") if poster_id else ""

            posts.append(
                CollectedPost(
                    source="discourse",
                    source_id=f"discourse_{domain}_{topic_id}",
                    community=f"discourse/{domain}",
                    language="en",
                    title=title,
                    content=content,
                    top_comments=comments,
                    url=f"{instance_url}/t/{slug}/{topic_id}",
                    score=topic.get("like_count", 0),
                    num_comments=topic.get("posts_count", 0),
                    author=author,
                    posted_at=topic["_posted_at"],
                    metadata_extra={
                        "views": topic.get("views", 0),
                        "reply_count": topic.get("reply_count", 0),
                        "instance": instance_url,
                        "category_id": topic.get("category_id"),
                        "tags": topic.get("tags", []),
                        "enriched": i in enrichment_results,
                    },
                )
            )

        logger.info(
            f"Discourse/{domain}/{identifier}: {len(posts)} topics collected "
            f"(listing {len(topics)}, after filters {len(candidates)}, "
            f"enriched {len(enrichment_results)}, "
            f"pinned={skipped_pinned}, old={skipped_old})"
        )
        return posts
