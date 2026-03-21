import asyncio
import logging
import re
from datetime import datetime

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

DEVTO_API = "https://dev.to/api"

# Mapping from named identifier to API params
IDENTIFIER_MAP = {
    "discuss_daily": {"tag": "discuss", "top": 1},
    "showdev": {"tag": "showdev", "top": 1},
}

MAX_BODY_LENGTH = 3000


def _strip_html(html: str) -> str:
    if not html:
        return ""
    clean = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", clean).strip()


class DevToCollector(BaseCollector):
    """Collects articles and comments from Dev.to (Forem API).

    source_config keys:
        identifier:      "discuss_daily" | "showdev" | "tag:{name}"
        hot_limit:        max articles to fetch (default 50)
        min_reactions:    minimum positive_reactions_count (default 1)
        min_comments:     minimum comments_count (default None)
                          Article passes if reactions >= min_reactions OR comments >= min_comments
        min_comments_for_fetch: minimum comments to fetch full comment list (default 5)
        top:              override 'top' API param for tag: identifiers (default 1)
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter

    def _parse_identifier(self, identifier: str, source_config: dict) -> dict:
        """Convert identifier to API query params."""
        if identifier in IDENTIFIER_MAP:
            return dict(IDENTIFIER_MAP[identifier])
        tag = identifier[4:] if identifier.startswith("tag:") else identifier
        top = source_config.get("top", 1)
        return {"tag": tag, "top": top}

    async def _fetch_article_body(
        self, client: httpx.AsyncClient, article_id: int, sem: asyncio.Semaphore
    ) -> str | None:
        """Fetch full article body via /articles/{id}."""
        async with sem:
            try:
                resp = await client.get(
                    f"{DEVTO_API}/articles/{article_id}",
                    headers={"User-Agent": "OpportunityRadar/0.1"},
                )
                resp.raise_for_status()
                data = resp.json()
                body = data.get("body_markdown", "")
                return body[:MAX_BODY_LENGTH] if body else None
            except Exception as e:
                logger.debug(f"Dev.to body fetch failed for article {article_id}: {e}")
                return None
            finally:
                await asyncio.sleep(0.35)

    async def _fetch_comments(
        self, client: httpx.AsyncClient, article_id: int, sem: asyncio.Semaphore
    ) -> list[dict]:
        """Fetch top-level comments for an article."""
        async with sem:
            try:
                resp = await client.get(
                    f"{DEVTO_API}/comments",
                    params={"a_id": str(article_id), "per_page": 50},
                    headers={"User-Agent": "OpportunityRadar/0.1"},
                )
                resp.raise_for_status()
                raw = resp.json()
                return [
                    {
                        "author": c.get("user", {}).get("username", ""),
                        "body": _strip_html(c.get("body_html", ""))[:500],
                        "score": 0,
                    }
                    for c in raw
                ]
            except Exception as e:
                logger.debug(f"Dev.to comments fetch failed for article {article_id}: {e}")
                return []
            finally:
                await asyncio.sleep(0.35)

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        limit = source_config.get("hot_limit", 50)
        min_reactions = source_config.get("min_reactions", 1)
        min_comments_threshold = source_config.get("min_comments")
        min_comments_for_fetch = source_config.get("min_comments_for_fetch", 5)

        params = self._parse_identifier(identifier, source_config)

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # ── Phase 1: Fetch article list ─────────────────────────
                per_page = min(limit, 100)
                articles: list[dict] = []
                max_pages = 3

                for page in range(1, max_pages + 1):
                    page_params = {**params, "page": page, "per_page": per_page}
                    resp = await client.get(
                        f"{DEVTO_API}/articles",
                        params=page_params,
                        headers={"User-Agent": "OpportunityRadar/0.1"},
                    )
                    resp.raise_for_status()
                    batch = resp.json()

                    if not batch:
                        break

                    articles.extend(batch)
                    if len(articles) >= limit or len(batch) < per_page:
                        break

                    if page < max_pages:
                        await asyncio.sleep(0.5)

                articles = articles[:limit]

                # ── Phase 2: Engagement filter ──────────────────────────
                engaged = []
                skipped = 0
                for article in articles:
                    reactions = article.get("positive_reactions_count", 0)
                    comments = article.get("comments_count", 0)
                    passes_reactions = reactions >= min_reactions
                    passes_comments = min_comments_threshold is not None and comments >= min_comments_threshold
                    if passes_reactions or passes_comments:
                        engaged.append(article)
                    else:
                        skipped += 1

                if skipped:
                    logger.debug(
                        f"Dev.to/{identifier}: engagement filter dropped {skipped}/{len(articles)}"
                    )

                # ── Phase 3: Fetch bodies concurrently ─────────────────
                sem = asyncio.Semaphore(3)
                bodies = await asyncio.gather(
                    *(self._fetch_article_body(client, a["id"], sem) for a in engaged)
                )

                # ── Phase 4: Build results with keyword filter + comments
                results: list[CollectedPost] = []

                for article, body in zip(engaged, bodies):
                    description = article.get("description", "")
                    content = body if body else description

                    title = article.get("title", "")
                    filter_text = f"{title} {content}"

                    if self._filter and not self._filter.should_keep(filter_text):
                        continue

                    # Fetch comments if engagement is high enough
                    comments: list[dict] = []
                    if article.get("comments_count", 0) >= min_comments_for_fetch:
                        comments = await self._fetch_comments(
                            client, article["id"], sem
                        )

                    tag_list = article.get("tag_list", [])
                    community = tag_list[0] if tag_list else identifier

                    try:
                        posted_at = datetime.fromisoformat(
                            article["published_at"].replace("Z", "+00:00")
                        ).timestamp()
                    except (ValueError, KeyError):
                        posted_at = 0.0

                    results.append(
                        CollectedPost(
                            source="devto",
                            source_id=f"devto_{article['id']}",
                            community=community,
                            language="en",
                            title=title,
                            content=content,
                            top_comments=comments,
                            url=article.get("url", ""),
                            score=article.get("positive_reactions_count", 0),
                            num_comments=article.get("comments_count", 0),
                            author=article.get("user", {}).get("username", ""),
                            posted_at=posted_at,
                        )
                    )

                logger.info(
                    f"Dev.to/{identifier}: {len(results)} articles collected "
                    f"(fetched {len(articles)}, engaged {len(engaged)}, "
                    f"after filter {len(results)})"
                )
                return results

        except Exception as e:
            logger.error(f"Dev.to/{identifier}: fetch failed: {e}")
            return []
