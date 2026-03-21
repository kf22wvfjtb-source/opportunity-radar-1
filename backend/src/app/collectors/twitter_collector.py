import asyncio
import logging
import time
from email.utils import parsedate_to_datetime

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

API_BASE = "https://api.twitterapi.io"
REQUEST_DELAY = 0.5  # seconds between API requests
DEFAULT_MAX_PAGES = 3
DEFAULT_MAX_AGE_HOURS = 48
DEFAULT_REPLY_MIN_SCORE = 10
DEFAULT_REPLY_LIMIT = 20


class TwitterCollector(BaseCollector):
    """Collects tweets from Twitter/X via TwitterAPI.io.

    source_config keys:
        identifier:      Twitter advanced search query string
        community:       Label for this search topic (e.g. "pain_points")
        max_pages:       Max pages to fetch (default 3, 20 tweets/page)
        max_age_hours:   Max tweet age in hours (default 48)
        reply_min_score: Min score (likes+RTs) to fetch replies (default 10)
        language:        Language tag for CollectedPost (default "en")
    """

    def __init__(self, api_key: str, keyword_filter: KeywordFilter | None = None):
        self._api_key = api_key
        self._filter = keyword_filter

    async def _search_tweets(
        self,
        client: httpx.AsyncClient,
        query: str,
        cursor: str | None = None,
    ) -> dict:
        """Call advanced_search endpoint. Returns raw JSON response."""
        url = f"{API_BASE}/twitter/tweet/advanced_search"
        params = {"query": query, "queryType": "Latest"}
        if cursor:
            params["cursor"] = cursor
        try:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
        except (httpx.HTTPError, Exception) as e:
            logger.warning(f"Twitter search failed: {e}")
            return {"tweets": [], "has_next_page": False}

    async def _fetch_replies(
        self,
        client: httpx.AsyncClient,
        tweet_id: str,
        limit: int = DEFAULT_REPLY_LIMIT,
    ) -> list[dict]:
        """Fetch replies for a tweet. Returns list of comment dicts."""
        url = f"{API_BASE}/twitter/tweet/replies"
        try:
            resp = await client.get(url, params={"tweetId": tweet_id})
            resp.raise_for_status()
            data = resp.json()
            replies = data.get("replies") or data.get("tweets", [])
            comments = []
            for r in replies[:limit]:
                author = r.get("author", {})
                comments.append({
                    "author": author.get("userName", "unknown"),
                    "body": r.get("text", ""),
                    "score": r.get("likeCount", 0),
                })
            return comments
        except (httpx.HTTPError, Exception) as e:
            logger.debug(f"Twitter replies for {tweet_id}: {e}")
            return []

    def _parse_created_at(self, created_at: str) -> float:
        """Parse Twitter's createdAt string to unix timestamp."""
        try:
            dt = parsedate_to_datetime(created_at)
            return dt.timestamp()
        except Exception:
            return 0.0

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        """Collect tweets matching the search query."""
        query = source_config["identifier"]
        community = source_config.get("community", "twitter")
        max_pages = source_config.get("max_pages", DEFAULT_MAX_PAGES)
        max_age_hours = source_config.get("max_age_hours", DEFAULT_MAX_AGE_HOURS)
        reply_min_score = source_config.get("reply_min_score", DEFAULT_REPLY_MIN_SCORE)
        language = source_config.get("language", "en")
        now = time.time()
        age_cutoff = now - max_age_hours * 3600

        async with httpx.AsyncClient(
            timeout=30.0,
            headers={
                "X-API-Key": self._api_key,
                "User-Agent": "OpportunityRadar/0.1",
            },
        ) as client:
            # Paginated search
            all_tweets: list[dict] = []
            seen_ids: set[str] = set()
            cursor = None

            for page in range(max_pages):
                if page > 0:
                    await asyncio.sleep(REQUEST_DELAY)

                data = await self._search_tweets(client, query, cursor)
                tweets = data.get("tweets", [])
                if not tweets:
                    break

                for tweet in tweets:
                    tid = tweet.get("id", "")
                    if tid and tid not in seen_ids:
                        seen_ids.add(tid)
                        all_tweets.append(tweet)

                if not data.get("has_next_page"):
                    break
                cursor = data.get("next_cursor")
                if not cursor:
                    break

            # Filter
            filtered: list[dict] = []
            for tweet in all_tweets:
                # Age filter
                posted_at = self._parse_created_at(tweet.get("createdAt", ""))
                if posted_at and posted_at < age_cutoff:
                    continue

                # Keyword filter
                if self._filter:
                    text = tweet.get("text", "")
                    if not self._filter.should_keep(text):
                        continue

                filtered.append(tweet)

            logger.info(
                f"Twitter [{community}]: {len(filtered)} tweets passed filters "
                f"(out of {len(all_tweets)} fetched)"
            )

            # Build results with optional reply fetching
            results: list[CollectedPost] = []
            for tweet in filtered:
                likes = tweet.get("likeCount", 0)
                retweets = tweet.get("retweetCount", 0)
                score = likes + retweets

                # Fetch replies for high-engagement tweets
                comments: list[dict] = []
                if score >= reply_min_score:
                    await asyncio.sleep(REQUEST_DELAY)
                    comments = await self._fetch_replies(client, tweet["id"])

                text = tweet.get("text", "")
                author = tweet.get("author", {})
                screen_name = author.get("userName", "unknown")
                hashtags_raw = tweet.get("entities", {}).get("hashtags", [])

                results.append(
                    CollectedPost(
                        source="twitter",
                        source_id=tweet["id"],
                        community=community,
                        language=language,
                        title=text[:100],
                        content=text,
                        top_comments=comments,
                        url=tweet.get("twitterUrl") or f"https://x.com/{screen_name}/status/{tweet['id']}",
                        score=score,
                        num_comments=tweet.get("replyCount", 0),
                        author=screen_name,
                        posted_at=self._parse_created_at(tweet.get("createdAt", "")),
                        metadata_extra={
                            "quote_count": tweet.get("quoteCount", 0),
                            "view_count": tweet.get("viewCount", "0"),
                            "hashtags": [h.get("text", "") for h in hashtags_raw],
                            "is_reply": tweet.get("isReply", False),
                        },
                    )
                )

            logger.info(
                f"Twitter [{community}]: {len(results)} tweets collected"
            )
            return results
