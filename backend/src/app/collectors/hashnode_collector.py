import logging
import time

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

HASHNODE_GQL = "https://gql.hashnode.com"

# Common tag IDs (Hashnode uses MongoDB ObjectIds for tags)
TAG_IDS: dict[str, str] = {
    "python": "56744721958ef13879b94d67",
    "javascript": "56744721958ef13879b94cad",
    "react": "56744722958ef13879b952ec",
    "nodejs": "56744722958ef13879b9504e",
    "devops": "56744723958ef13879b95663",
    "ai": "56744721958ef13879b94a81",
    "machinelearning": "56744722958ef13879b950d4",
    "web3": "620231a3c1d04b1e0c1e6f13",
    "rust": "56744723958ef13879b955a9",
    "golang": "56744722958ef13879b94f4e",
    "typescript": "5a3a2a8f091e0b001cc5c3da",
    "docker": "56744723958ef13879b95567",
    "kubernetes": "58a831ddb38caa59c4c91f66",
    "aws": "56744722958ef13879b94ec9",
}

FEED_QUERY = """query($first: Int!, $tags: [ObjectId!]) {
    feed(first: $first, filter: { type: FEATURED, tags: $tags }) {
        edges {
            node {
                id
                title
                brief
                url
                reactionCount
                replyCount
                publishedAt
                author { username }
                tags { name }
            }
        }
    }
}"""


class HashnodeCollector(BaseCollector):
    """Collector for Hashnode articles via public GraphQL API.

    Hashnode is a developer blogging platform with 28k+ Python articles alone.
    No authentication required for the feed query.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect articles from Hashnode.

        source_config expects:
            identifier: "tag:{slug}" (e.g. "tag:python") or "featured"
            hot_limit: number of articles to fetch (default 20)
        """
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 20)

        tag_ids = None
        if identifier.startswith("tag:"):
            tag_slug = identifier[len("tag:"):]
            tag_id = TAG_IDS.get(tag_slug.lower())
            if tag_id:
                tag_ids = [tag_id]
            else:
                logger.warning(f"Unknown Hashnode tag: {tag_slug}, using unfiltered feed")
        elif identifier != "featured":
            logger.warning(f"Unknown Hashnode identifier: {identifier}")
            return []

        variables: dict = {"first": min(limit, 20)}
        if tag_ids:
            variables["tags"] = tag_ids

        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                resp = await client.post(
                    HASHNODE_GQL,
                    json={"query": FEED_QUERY, "variables": variables},
                    headers={"Content-Type": "application/json"},
                )
                resp.raise_for_status()
                data = resp.json()
            except (httpx.HTTPError, Exception) as e:
                logger.warning(f"Hashnode API error: {e}")
                return []

        if "errors" in data:
            logger.warning(f"Hashnode GraphQL errors: {data['errors']}")
            return []

        edges = data.get("data", {}).get("feed", {}).get("edges", [])
        results: list[CollectedPost] = []

        for edge in edges[:limit]:
            node = edge.get("node", {})
            title = node.get("title", "")
            brief = node.get("brief", "") or ""
            content = brief or title
            tags = [t.get("name", "") for t in node.get("tags", [])]

            if self._filter and not self._filter.should_keep(
                f"{title} {content} {' '.join(tags)}"
            ):
                continue

            node_id = node.get("id", "")
            source_id = f"hashnode_{node_id}"

            posted_at = time.time()
            published = node.get("publishedAt", "")
            if published:
                try:
                    from datetime import datetime
                    dt = datetime.fromisoformat(published.replace("Z", "+00:00"))
                    posted_at = dt.timestamp()
                except (ValueError, TypeError):
                    pass

            author = node.get("author", {}).get("username", "")

            results.append(
                CollectedPost(
                    source="hashnode",
                    source_id=source_id,
                    community=f"hashnode/{identifier}",
                    language="en",
                    title=title,
                    content=content,
                    top_comments=[],
                    url=node.get("url", ""),
                    score=node.get("reactionCount", 0),
                    num_comments=node.get("replyCount", 0),
                    author=author,
                    posted_at=posted_at,
                    metadata_extra={
                        "tags": tags,
                        "reaction_count": node.get("reactionCount", 0),
                    },
                )
            )

        logger.info(f"Hashnode/{identifier}: {len(results)} articles collected")
        return results
