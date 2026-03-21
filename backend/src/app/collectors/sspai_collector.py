import asyncio
import logging
import re
import time

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

SSPAI_BASE = "https://sspai.com/api/v1"
SSPAI_HOME_API = f"{SSPAI_BASE}/article/index/page/get"
SSPAI_TAG_API = f"{SSPAI_BASE}/article/tag/page/get"
SSPAI_MATRIX_API = f"{SSPAI_BASE}/article/matrix/page/get"
SSPAI_DETAIL_API = f"{SSPAI_BASE}/article/info/get"

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(html: str) -> str:
    """Strip HTML tags and collapse whitespace."""
    text = _HTML_TAG_RE.sub("", html)
    return " ".join(text.split())


class SSPAICollector(BaseCollector):
    """Collector for SSPAI (少数派) articles via public API.

    Three collection modes routed by identifier prefix:
      - "tag:{tag_name}" → Tag API with pagination (high precision)
      - "matrix"         → Matrix API (community discovery)
      - "home"           → Homepage API (editorial supplement)

    All modes share cross-source dedup, timeliness filtering,
    and optional detail enrichment for high-engagement articles.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter
        self._seen_ids: set[int] = set()

    # ── Routing ────────────────────────────────────────────────────────────

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Route to the appropriate collection mode based on identifier."""
        identifier = source_config["identifier"]
        if identifier.startswith("tag:"):
            return await self._collect_tag(source_config)
        elif identifier == "matrix":
            return await self._collect_matrix(source_config)
        elif identifier == "home":
            return await self._collect_home(source_config)
        else:
            logger.warning(f"Unknown SSPAI identifier: {identifier}")
            return []

    # ── Shared helpers ─────────────────────────────────────────────────────

    def _filter_articles(
        self,
        articles: list[dict],
        max_age_hours: float,
        now: float,
    ) -> list[dict]:
        """Dedup → timeliness → keyword filter pipeline."""
        results: list[dict] = []
        for article in articles:
            article_id = article.get("id", 0)
            if not article_id or article_id in self._seen_ids:
                continue
            self._seen_ids.add(article_id)

            # Timeliness filter
            posted_at = article.get("released_time", 0) or 0
            if max_age_hours and posted_at:
                age_hours = (now - posted_at) / 3600
                if age_hours > max_age_hours:
                    continue

            # Keyword filter
            title = article.get("title", "")
            summary = article.get("summary", "")
            if self._filter and not self._filter.should_keep(f"{title} {summary}"):
                continue

            results.append(article)
        return results

    def _build_post(
        self,
        article: dict,
        community: str,
        body_text: str = "",
        tags: list[str] | None = None,
    ) -> CollectedPost:
        """Build a CollectedPost from an SSPAI article dict."""
        article_id = article.get("id", 0)
        title = article.get("title", "")
        summary = article.get("summary", "")
        content = body_text or summary or title

        author_info = article.get("author", {})
        author = author_info.get("nickname", "") if isinstance(author_info, dict) else ""

        posted_at = article.get("released_time", 0)
        if not posted_at:
            posted_at = time.time()

        like_count = article.get("like_count", 0)
        comment_count = article.get("comment_count", 0)

        extra: dict = {
            "like_count": like_count,
            "post_type": article.get("post_type", ""),
        }
        if tags:
            extra["tags"] = tags

        return CollectedPost(
            source="sspai",
            source_id=f"sspai_{article_id}",
            community=community,
            language="zh",
            title=title,
            content=content,
            top_comments=[],
            url=f"https://sspai.com/post/{article_id}",
            score=like_count,
            num_comments=comment_count,
            author=author,
            posted_at=posted_at,
            metadata_extra=extra,
        )

    async def _fetch_detail(
        self,
        client: httpx.AsyncClient,
        article_id: int,
        sem: asyncio.Semaphore,
    ) -> tuple[str, list[str]]:
        """Fetch article detail for body text and tags.

        Returns (body_plaintext, tag_names). Falls back to ("", []) on failure.
        """
        async with sem:
            try:
                resp = await client.get(
                    SSPAI_DETAIL_API,
                    params={"id": article_id},
                )
                resp.raise_for_status()
                data = resp.json().get("data", {})
                body_html = data.get("body", "")
                body_text = _strip_html(body_html)[:1500] if body_html else ""
                tag_list = data.get("tags", []) or []
                tags = [t.get("title", "") for t in tag_list if t.get("title")]
                return body_text, tags
            except Exception as e:
                logger.debug(f"SSPAI detail fetch failed for {article_id}: {e}")
                return "", []
            finally:
                await asyncio.sleep(0.3)

    def _should_enrich(self, article: dict) -> bool:
        """Check if article meets engagement threshold for detail enrichment."""
        return article.get("like_count", 0) >= 10 or article.get("comment_count", 0) >= 5

    async def _enrich_articles(
        self,
        client: httpx.AsyncClient,
        articles: list[dict],
    ) -> list[tuple[str, list[str]]]:
        """Enrich high-engagement articles with detail API. Returns (body, tags) per article."""
        sem = asyncio.Semaphore(3)
        enrich_indices = []
        enrich_tasks = []
        for i, article in enumerate(articles):
            if self._should_enrich(article):
                enrich_indices.append(i)
                enrich_tasks.append(self._fetch_detail(client, article.get("id", 0), sem))

        enriched = await asyncio.gather(*enrich_tasks) if enrich_tasks else []
        enrich_map = dict(zip(enrich_indices, enriched))

        return [enrich_map.get(i, ("", [])) for i in range(len(articles))]

    # ── Mode 1: Tag API ────────────────────────────────────────────────────

    async def _collect_tag(self, source_config: dict) -> list[CollectedPost]:
        """Collect from Tag API with pagination.

        source_config expects:
            identifier: "tag:{tag_name}" (e.g. "tag:效率工具")
            hot_limit: max articles (default 20)
            max_age_hours: skip articles older than this (default 0 = no filter)
        """
        identifier = source_config["identifier"]
        tag_name = identifier[len("tag:"):]
        limit = source_config.get("hot_limit", 20)
        max_age_hours = source_config.get("max_age_hours", 0)
        now = time.time()

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                all_articles: list[dict] = []
                offset = 0
                page_size = 10  # SSPAI tag API page size

                while len(all_articles) < limit:
                    resp = await client.get(
                        SSPAI_TAG_API,
                        params={"tag": tag_name, "offset": offset, "limit": page_size},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    articles = data.get("data", [])
                    if not isinstance(articles, list) or not articles:
                        break
                    all_articles.extend(articles)
                    offset += page_size
                    if len(articles) < page_size:
                        break

                filtered = self._filter_articles(all_articles[:limit], max_age_hours, now)

                # Detail enrichment for tag mode
                enrichments = await self._enrich_articles(client, filtered)

                results: list[CollectedPost] = []
                for article, (body_text, tags) in zip(filtered, enrichments):
                    results.append(self._build_post(
                        article=article,
                        community=f"sspai/tag/{tag_name}",
                        body_text=body_text,
                        tags=tags,
                    ))

                logger.info(
                    f"SSPAI/tag/{tag_name}: {len(results)} articles collected "
                    f"(from {len(all_articles)} raw, {offset // page_size} pages)"
                )
                return results

        except Exception as e:
            logger.warning(f"SSPAI tag collection failed for {tag_name}: {e}")
            return []

    # ── Mode 2: Matrix API ─────────────────────────────────────────────────

    async def _collect_matrix(self, source_config: dict) -> list[CollectedPost]:
        """Collect from Matrix API (community posts).

        source_config expects:
            identifier: "matrix"
            hot_limit: max articles (default 30)
            max_age_hours: skip articles older than this (default 0 = no filter)
        """
        limit = source_config.get("hot_limit", 30)
        max_age_hours = source_config.get("max_age_hours", 0)
        now = time.time()

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(
                    SSPAI_MATRIX_API,
                    params={"offset": 0, "limit": min(limit, 30)},
                )
                resp.raise_for_status()
                data = resp.json()
                articles = data.get("data", [])
                if not isinstance(articles, list):
                    logger.warning("SSPAI matrix: unexpected response format")
                    return []

                filtered = self._filter_articles(articles, max_age_hours, now)

                # Detail enrichment for matrix mode
                enrichments = await self._enrich_articles(client, filtered)

                results: list[CollectedPost] = []
                for article, (body_text, tags) in zip(filtered, enrichments):
                    results.append(self._build_post(
                        article=article,
                        community="sspai/matrix",
                        body_text=body_text,
                        tags=tags,
                    ))

                logger.info(f"SSPAI/matrix: {len(results)} articles collected (from {len(articles)} raw)")
                return results

        except Exception as e:
            logger.warning(f"SSPAI matrix collection failed: {e}")
            return []

    # ── Mode 3: Home API ───────────────────────────────────────────────────

    async def _collect_home(self, source_config: dict) -> list[CollectedPost]:
        """Collect from Homepage API (editorial picks).

        source_config expects:
            identifier: "home"
            hot_limit: max articles (default 10)
            max_age_hours: skip articles older than this (default 0 = no filter)
        """
        limit = source_config.get("hot_limit", 10)
        max_age_hours = source_config.get("max_age_hours", 0)
        now = time.time()

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.get(
                    SSPAI_HOME_API,
                    params={"limit": min(limit, 10), "offset": 0},
                )
                resp.raise_for_status()
                data = resp.json()
                articles = data.get("data", [])
                if not isinstance(articles, list):
                    logger.warning("SSPAI home: unexpected response format")
                    return []

                filtered = self._filter_articles(articles, max_age_hours, now)

                # No detail enrichment for home mode (editorial = lower priority)
                results: list[CollectedPost] = []
                for article in filtered:
                    results.append(self._build_post(
                        article=article,
                        community="sspai/home",
                    ))

                logger.info(f"SSPAI/home: {len(results)} articles collected (from {len(articles)} raw)")
                return results

        except Exception as e:
            logger.warning(f"SSPAI home collection failed: {e}")
            return []
