import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

SO_API = "https://api.stackexchange.com/2.3"

# Custom filter that includes body — register at api.stackexchange.com/docs
# or use "withbody" as the filter name
SO_FILTER = "withbody"


class StackOverflowCollector(BaseCollector):
    """Collects questions and answers from Stack Exchange sites.

    source_config keys:
        identifier:  "unresolved" | "bounty" | "tool_search" | "votes"
        site:        SE site name (default "stackoverflow")
        tags:        comma-separated tags to filter
        hot_limit:   max questions (default 50)
        days:        time window in days (default varies by mode)
    """

    MIN_BACKOFF = 10  # Minimum seconds to wait on 429 (SO sometimes sends Retry-After: 0)

    def __init__(self, api_key: str = "", keyword_filter: KeywordFilter | None = None):
        self._api_key = api_key
        self._filter = keyword_filter
        self._semaphore = asyncio.Semaphore(5)
        self._throttled = False  # Set True after persistent 429 — skip further requests

    def _base_params(self, site: str) -> dict:
        params = {"site": site, "filter": SO_FILTER}
        if self._api_key:
            params["key"] = self._api_key
        return params

    async def _get(self, client: httpx.AsyncClient, endpoint: str, params: dict) -> list[dict]:
        """Make a rate-limited GET request with 429 retry and return items."""
        if self._throttled:
            return []
        async with self._semaphore:
            for attempt in range(3):
                try:
                    resp = await client.get(
                        f"{SO_API}{endpoint}",
                        params=params,
                        headers={"User-Agent": "OpportunityRadar/0.1"},
                    )
                    if resp.status_code == 429:
                        raw_backoff = int(resp.headers.get("Retry-After", 0))
                        backoff = max(raw_backoff, self.MIN_BACKOFF * (attempt + 1))
                        backoff = min(backoff, 60)
                        logger.warning(f"SO 429 on {endpoint}, retry {attempt + 1} in {backoff}s")
                        await asyncio.sleep(backoff)
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    if data.get("backoff"):
                        await asyncio.sleep(data["backoff"])
                    else:
                        await asyncio.sleep(1.0)
                    return data.get("items", [])
                except Exception as e:
                    if attempt < 2:
                        await asyncio.sleep(5)
                        continue
                    logger.error(f"SO API error on {endpoint}: {e}")
                    return []
            logger.warning(f"SO persistent 429 on {endpoint}, throttling remaining requests")
            self._throttled = True
            return []

    async def _get_paginated(
        self,
        client: httpx.AsyncClient,
        endpoint: str,
        params: dict,
        limit: int,
        max_pages: int = 3,
    ) -> list[dict]:
        """Paginated GET — loops using `page` param and SE `has_more` flag."""
        all_items: list[dict] = []

        for page in range(1, max_pages + 1):
            if self._throttled:
                break
            page_params = {**params, "page": page}
            data = None
            async with self._semaphore:
                for attempt in range(3):
                    try:
                        resp = await client.get(
                            f"{SO_API}{endpoint}",
                            params=page_params,
                            headers={"User-Agent": "OpportunityRadar/0.1"},
                        )
                        if resp.status_code == 429:
                            raw_backoff = int(resp.headers.get("Retry-After", 0))
                            backoff = max(raw_backoff, self.MIN_BACKOFF * (attempt + 1))
                            backoff = min(backoff, 60)
                            logger.warning(f"SO 429 on {endpoint} page {page}, retry {attempt + 1} in {backoff}s")
                            await asyncio.sleep(backoff)
                            continue
                        resp.raise_for_status()
                        data = resp.json()
                        if data.get("backoff"):
                            await asyncio.sleep(data["backoff"])
                        else:
                            await asyncio.sleep(1.0)
                        break
                    except Exception as e:
                        if attempt < 2:
                            await asyncio.sleep(5)
                            continue
                        logger.error(f"SO API error on {endpoint} page {page}: {e}")
                        break

            if data is None:
                if not self._throttled:
                    logger.warning(f"SO persistent 429 on {endpoint}, throttling remaining requests")
                    self._throttled = True
                break

            items = data.get("items", [])
            if not items:
                break

            all_items.extend(items)
            if len(all_items) >= limit or not data.get("has_more", False):
                break

        return all_items[:limit]

    async def _fetch_questions(
        self, client: httpx.AsyncClient, identifier: str, config: dict
    ) -> list[dict]:
        """Fetch questions based on the identifier strategy."""
        site = config.get("site", "stackoverflow")
        limit = config.get("hot_limit", 50)
        tags = config.get("tags", "")
        params = {**self._base_params(site), "pagesize": min(limit, 100)}

        if identifier == "unresolved":
            # /questions/unanswered = questions with no upvoted or accepted answer
            days = config.get("days", 90)
            fromdate = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
            params.update({
                "order": "desc", "sort": "votes",
                "fromdate": fromdate,
            })
            if tags:
                params["tagged"] = tags.replace(",", ";")
            return await self._get_paginated(client, "/questions/unanswered", params, limit)
        elif identifier == "bounty":
            return await self._get_paginated(client, "/questions/featured", params, limit)
        elif identifier == "tool_search":
            queries = [
                "recommend a tool",
                "is there a library",
                "looking for a tool",
                "alternative to",
                "replacement for",
                "better way to",
                "any tool for",
                "wish there was",
                "someone should build",
                "frustrated with",
                "is there a service",
                "automate",
            ]
            all_items: list[dict] = []
            seen_ids: set[int] = set()
            per_query = max(limit // len(queries), 5)
            days = config.get("days", 365)
            fromdate = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
            for q in queries:
                q_params = {**params, "order": "desc", "sort": "activity", "q": q, "fromdate": fromdate}
                if tags:
                    q_params["tagged"] = tags.replace(",", ";")
                items = await self._get_paginated(
                    client, "/search/advanced", q_params, per_query, max_pages=2,
                )
                for item in items:
                    qid = item.get("question_id")
                    if qid and qid not in seen_ids:
                        seen_ids.add(qid)
                        all_items.append(item)
                if len(all_items) >= limit:
                    break
            return all_items[:limit]
        elif identifier == "votes":
            days = config.get("days", 90)
            fromdate = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
            params.update({
                "order": "desc", "sort": "votes",
                "min": 10,
                "fromdate": fromdate,
            })
            if tags:
                params["tagged"] = tags.replace(",", ";")
        else:
            params.update({"order": "desc", "sort": "votes"})
            if tags:
                params["tagged"] = tags.replace(",", ";")

        return await self._get_paginated(client, "/questions", params, limit)

    async def _fetch_answers_batch(
        self, client: httpx.AsyncClient, question_ids: list[int], site: str
    ) -> dict[int, list[dict]]:
        """Batch-fetch top 3 answers for multiple questions."""
        if not question_ids:
            return {}

        answers_by_qid: dict[int, list[dict]] = {qid: [] for qid in question_ids}

        # API allows up to 100 IDs per request
        for i in range(0, len(question_ids), 100):
            chunk = question_ids[i:i + 100]
            ids_str = ";".join(str(qid) for qid in chunk)
            params = {
                **self._base_params(site),
                "order": "desc", "sort": "votes",
                "filter": SO_FILTER, "pagesize": 3,
            }
            items = await self._get(client, f"/questions/{ids_str}/answers", params)
            for ans in items:
                qid = ans.get("question_id")
                if qid in answers_by_qid:
                    answers_by_qid[qid].append(ans)

        return answers_by_qid

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        site = source_config.get("site", "stackoverflow")

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                questions = await self._fetch_questions(client, identifier, source_config)

                # Filter out negative-score questions
                questions = [q for q in questions if q.get("score", 0) >= 0]

                # Batch fetch answers
                qids = [q["question_id"] for q in questions]
                answers_map = await self._fetch_answers_batch(client, qids, site)

        except Exception as e:
            logger.error(f"SO/{identifier}: fetch failed: {e}")
            return []

        results: list[CollectedPost] = []
        for q in questions:
            title = q.get("title", "")
            body = q.get("body", "")
            filter_text = f"{title} {body}"

            if self._filter and not self._filter.should_keep(filter_text):
                continue

            tags = q.get("tags", [])
            qid = q["question_id"]

            # Map answers to top_comments
            raw_answers = answers_map.get(qid, [])
            raw_answers.sort(key=lambda a: a.get("score", 0), reverse=True)
            top_comments = [
                {
                    "author": a.get("owner", {}).get("display_name", ""),
                    "body": a.get("body", "")[:500],
                    "score": a.get("score", 0),
                    "is_accepted": a.get("is_accepted", False),
                }
                for a in raw_answers[:3]
            ]

            results.append(
                CollectedPost(
                    source="stackoverflow",
                    source_id=f"so_{qid}",
                    community=",".join(tags),
                    language="en",
                    title=title,
                    content=body[:800] if body else "",
                    top_comments=top_comments,
                    url=q.get("link", ""),
                    score=q.get("score", 0),
                    num_comments=q.get("answer_count", 0),
                    author=q.get("owner", {}).get("display_name", ""),
                    posted_at=float(q.get("creation_date", 0)),
                    metadata_extra={
                        "view_count": q.get("view_count", 0),
                        "answer_count": q.get("answer_count", 0),
                        "is_answered": q.get("is_answered", False),
                        "accepted_answer_id": q.get("accepted_answer_id"),
                        "bounty_amount": q.get("bounty_amount", 0),
                        "tags": tags,
                        "se_site": site,
                    },
                )
            )

        logger.info(
            f"SO/{site}/{identifier}: {len(results)} questions collected "
            f"(out of {len(questions)} fetched)"
        )
        return results
