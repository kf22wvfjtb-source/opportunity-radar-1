import asyncio
import logging
import re
from datetime import datetime, timezone, timedelta

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

_HTML_TAG_RE = re.compile(r"<[^>]+>")

logger = logging.getLogger(__name__)

PH_API_URL = "https://api.producthunt.com/v2/api/graphql"

PH_POSTS_QUERY = """
query($first: Int!, $after: String, $postedAfter: DateTime, $topic: String, $order: PostsOrder) {
  posts(first: $first, after: $after, postedAfter: $postedAfter, topic: $topic, order: $order) {
    pageInfo { hasNextPage endCursor }
    edges {
      node {
        id name tagline description slug website
        votesCount commentsCount reviewsRating
        createdAt featuredAt url
        topics(first: 3) { edges { node { name slug } } }
        comments(first: 20) {
          edges { node { body votesCount } }
        }
      }
    }
  }
}
"""


class ProductHuntCollector(BaseCollector):
    """Collects product launches and comments from Product Hunt.

    source_config keys:
        identifier:  "today" | "featured" | topic slug (e.g. "developer-tools")
        hot_limit:   max posts (default 40)
        min_votes:   skip below this vote count (default 10)
        days_back:   days to look back (default 1 for today, 7 for topic/featured)
    """

    def __init__(self, token: str, keyword_filter: KeywordFilter | None = None):
        self._token = token
        self._filter = keyword_filter

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def _graphql(self, client: httpx.AsyncClient, variables: dict) -> dict | None:
        try:
            resp = await client.post(
                PH_API_URL,
                headers=self._headers(),
                json={"query": PH_POSTS_QUERY, "variables": variables},
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                logger.warning("Product Hunt rate limit hit, backing off 60s")
                await asyncio.sleep(60)
            else:
                logger.error(f"PH GraphQL HTTP error: {e}")
            return None
        except Exception as e:
            logger.error(f"PH GraphQL error: {e}")
            return None

    async def _fetch_posts(
        self, client: httpx.AsyncClient, limit: int,
        posted_after: str | None = None, topic: str | None = None,
    ) -> list[dict]:
        posts = []
        cursor = None
        page_size = min(20, limit)

        while len(posts) < limit:
            variables: dict = {"first": page_size, "order": "VOTES"}
            if cursor:
                variables["after"] = cursor
            if posted_after:
                variables["postedAfter"] = posted_after
            if topic:
                variables["topic"] = topic

            data = await self._graphql(client, variables)
            if not data:
                break

            page = data.get("data", {}).get("posts", {})
            edges = page.get("edges", [])
            if not edges:
                break

            posts.extend(e["node"] for e in edges if e.get("node"))

            page_info = page.get("pageInfo", {})
            if not page_info.get("hasNextPage"):
                break
            cursor = page_info.get("endCursor")
            await asyncio.sleep(0.2)

        return posts[:limit]

    def _build_content(self, node: dict) -> str:
        parts = ["[Product Launch]"]

        tagline = (node.get("tagline") or "").strip()
        if tagline:
            parts.append(f"Tagline: {tagline}")

        desc = (node.get("description") or "").strip()
        if desc:
            parts.append(f"What it solves: {desc}")

        # Traction signals — help pipeline gauge validated demand
        traction = []
        votes = node.get("votesCount", 0)
        comments_count = node.get("commentsCount", 0)
        traction.append(f"{votes} upvotes")
        traction.append(f"{comments_count} comments")
        rating = node.get("reviewsRating")
        if rating is not None:
            traction.append(f"rating {rating:.1f}/5")
        if node.get("featuredAt"):
            traction.append("featured")
        parts.append(f"Traction: {', '.join(traction)}")

        topics = [
            e["node"]["name"]
            for e in (node.get("topics") or {}).get("edges", [])
            if e.get("node")
        ]
        if topics:
            parts.append(f"Categories: {', '.join(topics)}")

        website = (node.get("website") or "").strip()
        if website:
            parts.append(f"Website: {website}")

        return "\n".join(parts)

    def _build_comments(self, node: dict) -> list[dict]:
        comments = []
        for edge in (node.get("comments") or {}).get("edges", []):
            c = edge.get("node", {})
            if not c:
                continue
            body = (c.get("body") or "").strip()
            if not body:
                continue
            body = _HTML_TAG_RE.sub("", body).strip()
            if not body:
                continue
            comments.append({
                "author": "",
                "body": body[:500],
                "score": c.get("votesCount", 0),
            })
        return comments

    def _get_community(self, node: dict, fallback: str) -> str:
        edges = (node.get("topics") or {}).get("edges", [])
        slugs = [
            e["node"]["slug"] for e in edges
            if e.get("node") and e["node"].get("slug")
        ]
        return slugs[0] if slugs else fallback

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 40)
        min_votes = source_config.get("min_votes", 10)
        days_back = source_config.get("days_back", 1)

        posted_after: str | None = None
        topic: str | None = None

        if identifier == "today":
            cutoff = datetime.now(timezone.utc) - timedelta(days=days_back)
            posted_after = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
        elif identifier == "featured":
            cutoff = datetime.now(timezone.utc) - timedelta(days=days_back if days_back != 1 else 7)
            posted_after = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            topic = identifier
            topic_days = days_back if days_back != 1 else 7
            cutoff = datetime.now(timezone.utc) - timedelta(days=topic_days)
            posted_after = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                raw_posts = await self._fetch_posts(
                    client, limit=limit, posted_after=posted_after, topic=topic
                )
        except Exception as e:
            logger.error(f"ProductHunt/{identifier}: fetch failed: {e}")
            return []

        results = []
        for node in raw_posts:
            votes = node.get("votesCount", 0)
            if votes < min_votes:
                continue

            title = f"{node.get('name', '')} — {node.get('tagline', '')}".strip(" —")
            content = self._build_content(node)
            comments = self._build_comments(node)

            if self._filter and not self._filter.should_keep(f"{title} {content}"):
                continue

            try:
                dt = datetime.fromisoformat(
                    node["createdAt"].replace("Z", "+00:00")
                )
                posted_at = dt.timestamp()
            except (ValueError, KeyError, AttributeError):
                posted_at = datetime.now(timezone.utc).timestamp()

            results.append(
                CollectedPost(
                    source="producthunt",
                    source_id=f"ph_{node.get('id', node.get('slug', ''))}",
                    community=self._get_community(node, fallback=identifier),
                    language="en",
                    title=title,
                    content=content,
                    top_comments=comments,
                    url=node.get("url") or f"https://www.producthunt.com/posts/{node.get('slug', '')}",
                    score=votes,
                    num_comments=node.get("commentsCount", 0),
                    author="",
                    posted_at=posted_at,
                )
            )

        logger.info(
            f"ProductHunt/{identifier}: {len(results)} posts collected "
            f"(min_votes={min_votes})"
        )
        return results
