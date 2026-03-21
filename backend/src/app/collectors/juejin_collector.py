import asyncio
import logging
import time

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

JUEJIN_CATE_FEED_API = "https://api.juejin.cn/recommend_api/v1/article/recommend_cate_feed"
JUEJIN_SEARCH_API = "https://api.juejin.cn/search_api/v1/search"
JUEJIN_HOT_RANK_API = "https://api.juejin.cn/content_api/v1/content/article_rank"
JUEJIN_COMMENT_API = "https://api.juejin.cn/interact_api/v1/comment/list"

# Category IDs for Juejin
CATEGORY_IDS: dict[str, str] = {
    "backend": "6809637769959178254",
    "frontend": "6809637767543259144",
    "android": "6809635626879549454",
    "ios": "6809635626661445640",
    "ai": "6809637773935378440",
    "devtools": "6809637771511070734",
    "all": "1",
}


class JuejinCollector(BaseCollector):
    """Collector for Juejin (掘金) articles via public API.

    Three collection modes routed by identifier prefix:
      - "search:{group}"  → Search API with keyword queries (primary signal)
      - "hot:{category}"  → Hot ranking API (trend supplement)
      - "cate:{category}" → Category feed with quality filters (fresh content)

    All modes share cross-source dedup and comment fetching.
    """

    def __init__(self, keyword_filter: KeywordFilter | None = None):
        self._filter = keyword_filter
        self._seen_ids: set[str] = set()

    # ── Routing ────────────────────────────────────────────────────────────

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Route to the appropriate collection mode based on identifier prefix."""
        identifier = source_config["identifier"]
        if identifier.startswith("search:"):
            return await self._collect_search(source_config)
        elif identifier.startswith("hot:"):
            return await self._collect_hot_ranking(source_config)
        elif identifier.startswith("cate:"):
            return await self._collect_cate_feed(source_config)
        else:
            logger.warning(f"Unknown Juejin identifier: {identifier}")
            return []

    # ── Shared helpers ─────────────────────────────────────────────────────

    async def _fetch_comments(
        self, client: httpx.AsyncClient, article_id: str, sem: asyncio.Semaphore
    ) -> list[dict]:
        """Fetch top comments for an article."""
        async with sem:
            try:
                resp = await client.post(
                    JUEJIN_COMMENT_API,
                    json={
                        "item_id": article_id,
                        "item_type": 2,
                        "cursor": "0",
                        "limit": 10,
                        "sort": 0,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                comments = []
                for c in data.get("data", []) or []:
                    ci = c.get("comment_info", {})
                    ui = c.get("user_info", {})
                    body = ci.get("comment_content", "")
                    if body:
                        comments.append({
                            "author": ui.get("user_name", ""),
                            "body": body[:500],
                            "score": ci.get("digg_count", 0),
                        })
                return comments
            except Exception as e:
                logger.debug(f"Juejin comment fetch failed for {article_id}: {e}")
                return []
            finally:
                await asyncio.sleep(0.2)

    def _build_post(
        self,
        article_id: str,
        title: str,
        brief: str,
        author: str,
        posted_at: float,
        views: int,
        digg: int,
        comments_count: int,
        collect_count: int,
        tags: list[str],
        community: str,
        top_comments: list[dict],
    ) -> CollectedPost:
        """Build a CollectedPost from article fields."""
        # Enrich short content with comment text for better LLM analysis
        content = brief or title
        if len(content) < 200 and top_comments:
            comment_text = " | ".join(
                c["body"][:300] for c in top_comments[:3] if c.get("body")
            )
            if comment_text:
                content = f"{content}\n---\n{comment_text}"
            if len(content) > 3000:
                content = content[:3000]

        return CollectedPost(
            source="juejin",
            source_id=f"juejin_{article_id}",
            community=community,
            language="zh",
            title=title,
            content=content,
            top_comments=top_comments,
            url=f"https://juejin.cn/post/{article_id}",
            score=digg + collect_count,
            num_comments=comments_count,
            author=author,
            posted_at=posted_at,
            metadata_extra={
                "views": views,
                "digg": digg,
                "collect": collect_count,
                "tags": tags,
            },
        )

    def _parse_ctime(self, ctime) -> float:
        """Parse Juejin ctime (str or int) to unix timestamp."""
        if ctime:
            try:
                return float(ctime)
            except (ValueError, TypeError):
                pass
        return time.time()

    # ── Mode 1: Search API ─────────────────────────────────────────────────

    async def _collect_search(self, source_config: dict) -> list[CollectedPost]:
        """Collect via Search API with keyword queries.

        source_config expects:
            identifier: "search:{group}" (e.g. "search:pain_points")
            search_queries: list of keyword strings
            search_sort: sort type (0=relevance, 1=time, 2=hot). Default 2.
            hot_limit: max total results after dedup (default 30)
            per_query_limit: max results per keyword (default 8), prevents one topic dominating
            min_views: skip articles with fewer views (default 0)
        """
        community = source_config["identifier"]
        queries = source_config.get("search_queries", [])
        sort_type = source_config.get("search_sort", 2)
        limit = source_config.get("hot_limit", 30)
        per_query_limit = source_config.get("per_query_limit", 8)
        min_views = source_config.get("min_views", 0)

        if not queries:
            logger.warning(f"Juejin search: no search_queries for {community}")
            return []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                # Phase 1: Run keyword searches, dedup by article_id
                raw_articles: list[dict] = []

                for query in queries:
                    payload = {
                        "search_type": 2,
                        "key_word": query,
                        "sort_type": sort_type,
                        "limit": 20,
                        "cursor": "0",
                    }
                    try:
                        resp = await client.post(JUEJIN_SEARCH_API, json=payload)
                        resp.raise_for_status()
                        data = resp.json()
                        query_count = 0
                        for item in data.get("data", []) or []:
                            if query_count >= per_query_limit:
                                break
                            rm = item.get("result_model", {})
                            art = rm.get("article_info", {})
                            aid = art.get("article_id", "")
                            if aid and aid not in self._seen_ids:
                                self._seen_ids.add(aid)
                                raw_articles.append(art)
                                query_count += 1
                    except Exception as e:
                        logger.debug(f"Juejin search failed for '{query}': {e}")

                raw_articles = raw_articles[:limit]

                # Phase 2: Engagement + keyword filter
                filtered: list[dict] = []
                for art in raw_articles:
                    if min_views and art.get("view_count", 0) < min_views:
                        continue
                    title = art.get("title", "")
                    brief = art.get("brief_content", "") or ""
                    if self._filter and not self._filter.should_keep(f"{title} {brief}"):
                        continue
                    filtered.append(art)

                # Phase 3: Fetch comments concurrently
                sem = asyncio.Semaphore(5)
                all_comments = await asyncio.gather(
                    *(self._fetch_comments(client, a.get("article_id", ""), sem) for a in filtered)
                )

                # Phase 4: Build results
                results: list[CollectedPost] = []
                for art, comments in zip(filtered, all_comments):
                    results.append(self._build_post(
                        article_id=art.get("article_id", ""),
                        title=art.get("title", ""),
                        brief=art.get("brief_content", "") or "",
                        author="",  # search API doesn't return author
                        posted_at=self._parse_ctime(art.get("ctime", "")),
                        views=art.get("view_count", 0),
                        digg=art.get("digg_count", 0),
                        comments_count=art.get("comment_count", 0),
                        collect_count=art.get("collect_count", 0),
                        tags=[],
                        community=community,
                        top_comments=comments,
                    ))

                logger.info(
                    f"Juejin/{community}: {len(results)} articles collected "
                    f"from {len(queries)} queries ({len(raw_articles)} raw)"
                )
                return results

        except Exception as e:
            logger.error(f"Juejin search collection failed for {community}: {e}")
            return []

    # ── Mode 2: Hot Ranking API ────────────────────────────────────────────

    async def _collect_hot_ranking(self, source_config: dict) -> list[CollectedPost]:
        """Collect from Hot Ranking API.

        source_config expects:
            identifier: "hot:{category}" (e.g. "hot:all", "hot:ai")
            hot_limit: max articles (default 30)
        """
        identifier = source_config["identifier"]
        category = identifier[len("hot:"):]
        category_id = CATEGORY_IDS.get(category)
        limit = source_config.get("hot_limit", 30)

        if not category_id:
            logger.warning(f"Unknown Juejin hot category: {category}")
            return []

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
                    JUEJIN_HOT_RANK_API,
                    params={"category_id": category_id, "type": "hot"},
                )
                resp.raise_for_status()
                data = resp.json()

                items = data.get("data", []) or []

                # Phase 1: Dedup + keyword filter
                filtered: list[dict] = []
                for item in items[:limit]:
                    content = item.get("content", {})
                    content_id = str(content.get("content_id", ""))
                    if not content_id or content_id in self._seen_ids:
                        continue
                    self._seen_ids.add(content_id)

                    title = content.get("title", "")
                    brief = content.get("brief", "") or ""
                    if self._filter and not self._filter.should_keep(f"{title} {brief}"):
                        continue
                    filtered.append(item)

                # Phase 2: Fetch comments concurrently
                sem = asyncio.Semaphore(5)
                all_comments = await asyncio.gather(
                    *(self._fetch_comments(
                        client, str(it.get("content", {}).get("content_id", "")), sem
                    ) for it in filtered)
                )

                # Phase 3: Build results
                results: list[CollectedPost] = []
                for item, comments in zip(filtered, all_comments):
                    content = item.get("content", {})
                    counter = item.get("content_counter", {})
                    author_info = item.get("author", {})
                    content_id = str(content.get("content_id", ""))

                    results.append(self._build_post(
                        article_id=content_id,
                        title=content.get("title", ""),
                        brief=content.get("brief", "") or "",
                        author=author_info.get("name", ""),
                        posted_at=self._parse_ctime(content.get("ctime", "")),
                        views=counter.get("view", 0),
                        digg=counter.get("digg", 0),
                        comments_count=counter.get("comment_count", 0),
                        collect_count=counter.get("collect", 0),
                        tags=[],
                        community=f"juejin/hot/{category}",
                        top_comments=comments,
                    ))

                logger.info(
                    f"Juejin/hot/{category}: {len(results)} articles collected "
                    f"(from {len(items)} ranked)"
                )
                return results

        except Exception as e:
            logger.error(f"Juejin hot ranking failed for {category}: {e}")
            return []

    # ── Mode 3: Category Feed (optimized) ──────────────────────────────────

    async def _collect_cate_feed(self, source_config: dict) -> list[CollectedPost]:
        """Collect from category feed with timeliness and engagement filters.

        source_config expects:
            identifier: "cate:{category}" (e.g. "cate:frontend")
            hot_limit: max articles (default 20)
            max_age_hours: skip articles older than this (default 0 = no filter)
            min_views: skip articles with fewer views (default 0 = no filter)
        """
        identifier = source_config["identifier"]
        category = identifier[len("cate:"):]
        category_id = CATEGORY_IDS.get(category)
        limit = source_config.get("hot_limit", 20)
        max_age_hours = source_config.get("max_age_hours", 0)
        min_views = source_config.get("min_views", 0)

        if not category_id:
            logger.warning(f"Unknown Juejin category: {category}")
            return []

        now = time.time()

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                payload = {
                    "sort_type": 200,
                    "cursor": "0",
                    "limit": min(limit, 20),
                    "id_type": 2,
                    "cate_id": category_id,
                }
                resp = await client.post(JUEJIN_CATE_FEED_API, json=payload)
                resp.raise_for_status()
                data = resp.json()

                items = data.get("data", [])
                if not isinstance(items, list):
                    logger.warning("Juejin cate_feed: unexpected response format")
                    return []

                # Phase 1: Dedup + quality filters + keyword filter
                filtered: list[dict] = []
                filtered_count = 0

                for item in items[:limit]:
                    article = item.get("article_info", {})

                    article_id = article.get("article_id", "")
                    if not article_id or article_id in self._seen_ids:
                        continue
                    self._seen_ids.add(article_id)

                    # Timeliness filter
                    posted_at = self._parse_ctime(article.get("ctime", ""))
                    if max_age_hours:
                        age_hours = (now - posted_at) / 3600
                        if age_hours > max_age_hours:
                            filtered_count += 1
                            continue

                    # Engagement filter
                    views = article.get("view_count", 0)
                    if min_views and views < min_views:
                        filtered_count += 1
                        continue

                    title = article.get("title", "")
                    brief = article.get("brief_content", "") or ""
                    tag_list = item.get("tags", [])
                    tags = [t.get("tag_name", "") for t in tag_list if t.get("tag_name")]

                    if self._filter and not self._filter.should_keep(
                        f"{title} {brief} {' '.join(tags)}"
                    ):
                        continue

                    filtered.append(item)

                # Phase 2: Fetch comments concurrently
                sem = asyncio.Semaphore(5)
                all_comments = await asyncio.gather(
                    *(self._fetch_comments(
                        client, it.get("article_info", {}).get("article_id", ""), sem
                    ) for it in filtered)
                )

                # Phase 3: Build results
                results: list[CollectedPost] = []
                for item, comments in zip(filtered, all_comments):
                    article = item.get("article_info", {})
                    author_info = item.get("author_user_info", {})
                    tag_list = item.get("tags", [])
                    tags = [t.get("tag_name", "") for t in tag_list if t.get("tag_name")]

                    results.append(self._build_post(
                        article_id=article.get("article_id", ""),
                        title=article.get("title", ""),
                        brief=article.get("brief_content", "") or "",
                        author=author_info.get("user_name", ""),
                        posted_at=self._parse_ctime(article.get("ctime", "")),
                        views=article.get("view_count", 0),
                        digg=article.get("digg_count", 0),
                        comments_count=article.get("comment_count", 0),
                        collect_count=article.get("collect_count", 0),
                        tags=tags,
                        community=f"juejin/{category}",
                        top_comments=comments,
                    ))

                logger.info(
                    f"Juejin/{category}: {len(results)} articles collected "
                    f"({filtered_count} filtered, from {len(items)} raw)"
                )
                return results

        except Exception as e:
            logger.error(f"Juejin cate_feed failed for {category}: {e}")
            return []
