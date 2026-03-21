import asyncio
import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.collectors.base import BaseCollector, CollectedPost
from app.collectors.keyword_filter import KeywordFilter

logger = logging.getLogger(__name__)

GITHUB_API = "https://api.github.com"
GITHUB_GRAPHQL = "https://api.github.com/graphql"

DISCUSSION_SEARCH_QUERY = """
query($query: String!, $first: Int!) {
  search(query: $query, type: DISCUSSION, first: $first) {
    discussionCount
    nodes {
      ... on Discussion {
        id
        number
        title
        body
        url
        createdAt
        upvoteCount
        author { login }
        isAnswered
        comments { totalCount }
        reactionGroups {
          content
          reactors { totalCount }
        }
        repository {
          nameWithOwner
          stargazerCount
        }
        category { name }
      }
    }
  }
}
"""

ME_TOO_MARKERS = [
    "+1", "same here", "me too", "same issue", "still happening",
    "also having this", "facing this too", "bump", "any update",
    "still needed", "this would be great", "second this",
    "same problem", "would also love",
]


class GitHubCollector(BaseCollector):
    """Collects GitHub issues as pain-point signals.

    source_config keys:
        identifier:   search query string OR "owner/repo" for repo mode
        type:         "search" | "repo_issues" (default "search")
        hot_limit:    max issues (default 50)
        fetch_comments: whether to fetch comments (default True)
        max_comments_per_issue: cap per issue (default 5)
        labels:       label filter for repo mode (comma-separated)
        state:        "open" | "closed" | "all" (default "open")
        min_reactions: minimum reactions to include (default 3)
        signal_type:  optional tag stored in metadata_extra
    """

    def __init__(self, token: str = "", keyword_filter: KeywordFilter | None = None):
        self._token = token
        self._filter = keyword_filter
        self._search_semaphore = asyncio.Semaphore(3)
        self._rest_semaphore = asyncio.Semaphore(10)
        self._seen_ids: set[str] = set()  # cross-source dedup within pipeline run
        self._shared_client: httpx.AsyncClient | None = None
        self._client_refcount = 0

    MAX_RETRIES = 3
    RETRY_BACKOFF = [2.0, 5.0, 10.0]
    CLIENT_TIMEOUT = 60.0

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create a shared httpx client (connection reuse across sources)."""
        if self._shared_client is None or self._shared_client.is_closed:
            self._shared_client = httpx.AsyncClient(
                timeout=self.CLIENT_TIMEOUT,
                follow_redirects=True,
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        self._client_refcount += 1
        return self._shared_client

    async def _release_client(self):
        """Release a reference to the shared client; close when last user is done."""
        self._client_refcount -= 1
        if self._client_refcount <= 0 and self._shared_client and not self._shared_client.is_closed:
            await self._shared_client.aclose()
            self._shared_client = None
            self._client_refcount = 0

    def _headers(self) -> dict:
        h = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "OpportunityRadar/0.1",
        }
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    async def _request_with_retry(
        self, client: httpx.AsyncClient, method: str, url: str, **kwargs
    ) -> httpx.Response:
        """HTTP request with retry on 403/429 rate limits."""
        for attempt in range(self.MAX_RETRIES):
            resp = await getattr(client, method)(url, **kwargs)
            if resp.status_code not in (403, 429):
                return resp
            # Rate limited — use Retry-After header or exponential backoff
            retry_after = resp.headers.get("Retry-After")
            if retry_after:
                wait = min(float(retry_after), 60.0)
            else:
                wait = self.RETRY_BACKOFF[min(attempt, len(self.RETRY_BACKOFF) - 1)]
            logger.warning(
                f"GitHub rate limit ({resp.status_code}), retry {attempt + 1}/{self.MAX_RETRIES} "
                f"after {wait}s"
            )
            await asyncio.sleep(wait)
        return resp  # return last response even if still rate-limited

    @staticmethod
    def _days_open(created_at: str, closed_at: str | None) -> int:
        try:
            created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            end = (
                datetime.fromisoformat(closed_at.replace("Z", "+00:00"))
                if closed_at
                else datetime.now(timezone.utc)
            )
            return max((end - created).days, 0)
        except (ValueError, TypeError):
            return 0

    @staticmethod
    def _count_me_too(comments: list[dict]) -> int:
        count = 0
        for c in comments:
            body = c.get("body", "").lower()
            if len(body) < 200 and any(m in body for m in ME_TOO_MARKERS):
                count += 1
        return count

    @staticmethod
    def _compute_score(
        reactions_plus_one: int,
        days_open: int,
        me_too_count: int,
        eyes: int,
        has_assignee: bool,
    ) -> int:
        base = reactions_plus_one + me_too_count + (eyes // 2)
        age_mult = 1.0 + min(days_open / 365, 2.0)
        abandoned_bonus = 20 if not has_assignee else 0
        return int(base * age_mult + abandoned_bonus)

    async def _search_issues(
        self, client: httpx.AsyncClient, query: str, limit: int
    ) -> list[dict]:
        """Search issues globally using GitHub Search API."""
        # Auto-inject time constraint to avoid stale historical results
        if "created:" not in query:
            cutoff = (datetime.now(timezone.utc) - timedelta(days=180)).strftime("%Y-%m-%d")
            query = f"{query} created:>{cutoff}"

        items = []
        page = 1
        per_page = min(limit, 100)

        while len(items) < limit:
            async with self._search_semaphore:
                try:
                    resp = await self._request_with_retry(
                        client, "get",
                        f"{GITHUB_API}/search/issues",
                        params={"q": query, "per_page": per_page, "page": page, "sort": "reactions"},
                        headers=self._headers(),
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    batch = data.get("items", [])
                    if not batch:
                        break
                    items.extend(batch)
                    if len(batch) < per_page:
                        break  # last page
                    page += 1
                    await asyncio.sleep(2.0)  # Search API: 30 req/min
                except Exception as e:
                    logger.error(f"GitHub search error: {e}")
                    break

        return items[:limit]

    async def _fetch_repo_issues(
        self, client: httpx.AsyncClient, repo: str, config: dict
    ) -> tuple[list[dict], dict]:
        """Fetch issues from a specific repo + repo metadata."""
        limit = config.get("hot_limit", 50)
        state = config.get("state", "open")
        labels = config.get("labels", "")

        # Fetch repo metadata
        repo_meta = {"full_name": repo, "stargazers_count": 0}
        async with self._rest_semaphore:
            try:
                resp = await self._request_with_retry(
                    client, "get",
                    f"{GITHUB_API}/repos/{repo}",
                    headers=self._headers(),
                )
                if resp.status_code == 200:
                    repo_meta = resp.json()
            except Exception:
                pass

        # Fetch issues
        params = {
            "state": state,
            "sort": "reactions",
            "direction": "desc",
            "per_page": min(limit, 100),
        }
        if labels:
            params["labels"] = labels

        async with self._rest_semaphore:
            try:
                resp = await self._request_with_retry(
                    client, "get",
                    f"{GITHUB_API}/repos/{repo}/issues",
                    params=params,
                    headers=self._headers(),
                )
                resp.raise_for_status()
                issues = resp.json()
            except Exception as e:
                logger.error(f"GitHub repo issues error for {repo}: {e}")
                return [], repo_meta

        return issues[:limit], repo_meta

    async def _fetch_issue_comments(
        self, client: httpx.AsyncClient, comments_url: str, max_comments: int
    ) -> list[dict]:
        """Fetch comments for a single issue."""
        async with self._rest_semaphore:
            try:
                resp = await self._request_with_retry(
                    client, "get",
                    comments_url,
                    params={"per_page": min(max_comments, 100)},
                    headers=self._headers(),
                )
                if resp.status_code == 200:
                    return resp.json()
            except Exception as e:
                logger.debug(f"GitHub comments fetch failed: {e}")
        return []

    async def _search_discussions(
        self, client: httpx.AsyncClient, query: str, limit: int
    ) -> list[dict]:
        """Search discussions using GraphQL API."""
        async with self._search_semaphore:
            try:
                resp = await self._request_with_retry(
                    client, "post",
                    GITHUB_GRAPHQL,
                    json={
                        "query": DISCUSSION_SEARCH_QUERY,
                        "variables": {"query": query, "first": min(limit, 100)},
                    },
                    headers=self._headers(),
                )
                resp.raise_for_status()
                data = resp.json()
                return data.get("data", {}).get("search", {}).get("nodes", [])
            except Exception as e:
                logger.error(f"GitHub Discussions search error: {e}")
                return []

    async def _search_trending_repos(
        self, client: httpx.AsyncClient, query: str, limit: int
    ) -> list[dict]:
        """Search repositories using GitHub Search API (for trending detection)."""
        async with self._search_semaphore:
            try:
                resp = await self._request_with_retry(
                    client, "get",
                    f"{GITHUB_API}/search/repositories",
                    params={"q": query, "per_page": min(limit, 100), "sort": "stars", "order": "desc"},
                    headers=self._headers(),
                )
                resp.raise_for_status()
                return resp.json().get("items", [])
            except Exception as e:
                logger.error(f"GitHub trending repos search error: {e}")
                return []

    def _process_discussion(self, disc: dict, source_config: dict) -> CollectedPost | None:
        """Convert a GraphQL Discussion node into a CollectedPost."""
        # Filter by repo stars (skip discussions from low-star repos)
        repo_info = disc.get("repository", {})
        min_repo_stars = source_config.get("min_repo_stars", 0)
        if min_repo_stars and repo_info.get("stargazerCount", 0) < min_repo_stars:
            return None

        title = disc.get("title", "")
        body = disc.get("body") or ""
        filter_text = f"{title} {body}"

        if self._filter and not self._filter.should_keep(filter_text):
            return None

        # Extract reactions from reactionGroups
        thumbs_up = 0
        eyes = 0
        total_positive_reactions = 0
        positive_types = {"THUMBS_UP", "HEART", "HOORAY", "ROCKET", "LAUGH"}
        for group in disc.get("reactionGroups", []):
            count = group.get("reactors", {}).get("totalCount", 0)
            content = group.get("content", "")
            if content == "THUMBS_UP":
                thumbs_up = count
            elif content == "EYES":
                eyes = count
            if content in positive_types:
                total_positive_reactions += count

        upvotes = disc.get("upvoteCount", 0)
        engagement = upvotes + total_positive_reactions

        min_reactions = source_config.get("min_reactions", 3)
        if engagement < min_reactions:
            return None

        repo_name = repo_info.get("nameWithOwner", "github/discussions")
        author = disc.get("author", {})

        try:
            posted_at = datetime.fromisoformat(
                disc["createdAt"].replace("Z", "+00:00")
            ).timestamp()
        except (ValueError, KeyError):
            posted_at = 0.0

        days = self._days_open(disc.get("createdAt", ""), None)
        # For discussions: use total engagement, no abandoned_bonus (has_assignee=True suppresses it)
        score = self._compute_score(engagement, days, 0, eyes, True)

        return CollectedPost(
            source="github",
            source_id=f"gh_{disc.get('id', '')}",
            community=repo_name,
            language="en",
            title=title,
            content=body[:3000] if body else "",
            top_comments=[],
            url=disc.get("url", ""),
            score=score,
            num_comments=disc.get("comments", {}).get("totalCount", 0),
            author=author.get("login", "") if author else "",
            posted_at=posted_at,
            metadata_extra={
                "github_item_type": "discussion",
                "signal_type": source_config.get("signal_type", ""),
                "repo_full_name": repo_name,
                "repo_stars": repo_info.get("stargazerCount", 0),
                "is_answered": disc.get("isAnswered", False),
                "category": disc.get("category", {}).get("name", ""),
                "upvotes": upvotes,
                "reactions": {"thumbs_up": thumbs_up, "eyes": eyes, "total_positive": total_positive_reactions},
                "days_open": days,
            },
        )

    async def collect(self, source_config: dict) -> list[CollectedPost]:
        identifier = source_config["identifier"]
        mode = source_config.get("type", "search")
        limit = source_config.get("hot_limit", 50)
        fetch_comments = source_config.get("fetch_comments", True)
        max_comments = source_config.get("max_comments_per_issue", 5)
        min_reactions = source_config.get("min_reactions", 3)

        try:
            client = await self._get_client()
            try:
                if mode == "discussion":
                    discussions = await self._search_discussions(client, identifier, limit)
                    results = []
                    for disc in discussions:
                        node_id = disc.get("id", "")
                        if node_id in self._seen_ids:
                            continue
                        self._seen_ids.add(node_id)
                        post = self._process_discussion(disc, source_config)
                        if post:
                            results.append(post)
                    logger.info(
                        f"GitHub/discussion/{identifier[:50]}: {len(results)} discussions collected "
                        f"(out of {len(discussions)} fetched)"
                    )
                    return results

                if mode == "trending":
                    # Inject time constraint if max_age_days specified
                    max_age_days = source_config.get("max_age_days")
                    if max_age_days and "created:" not in identifier:
                        cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).strftime("%Y-%m-%d")
                        identifier = f"{identifier} created:>{cutoff}"

                    repos = await self._search_trending_repos(client, identifier, limit)
                    results = []
                    for repo in repos:
                        node_id = repo.get("node_id", repo.get("id", ""))
                        if str(node_id) in self._seen_ids:
                            continue
                        self._seen_ids.add(str(node_id))

                        title = repo.get("full_name", "")
                        description = repo.get("description") or ""
                        filter_text = f"{title} {description}"

                        if self._filter and not self._filter.should_keep(filter_text):
                            continue

                        try:
                            posted_at = datetime.fromisoformat(
                                repo["created_at"].replace("Z", "+00:00")
                            ).timestamp()
                        except (ValueError, KeyError):
                            posted_at = 0.0

                        stars = repo.get("stargazers_count", 0)
                        results.append(
                            CollectedPost(
                                source="github",
                                source_id=f"gh_{repo.get('node_id', repo.get('id', ''))}",
                                community=repo.get("full_name", ""),
                                language="en",
                                title=title,
                                content=description[:3000],
                                top_comments=[],
                                url=repo.get("html_url", ""),
                                score=stars,
                                num_comments=0,
                                author=repo.get("owner", {}).get("login", "") if repo.get("owner") else "",
                                posted_at=posted_at,
                                metadata_extra={
                                    "github_item_type": "trending_repo",
                                    "signal_type": source_config.get("signal_type", ""),
                                    "repo_full_name": repo.get("full_name", ""),
                                    "repo_stars": stars,
                                    "forks": repo.get("forks_count", 0),
                                    "language": repo.get("language", ""),
                                    "topics": repo.get("topics", []),
                                },
                            )
                        )
                    logger.info(
                        f"GitHub/trending/{identifier[:50]}: {len(results)} repos collected "
                        f"(out of {len(repos)} fetched)"
                    )
                    return results

                repo_meta = {"full_name": "global", "stargazers_count": 0}

                if mode == "repo_issues":
                    issues, repo_meta = await self._fetch_repo_issues(
                        client, identifier, source_config
                    )
                else:
                    # Inject time constraint from max_age_days if specified
                    max_age_days = source_config.get("max_age_days")
                    if max_age_days and "created:" not in identifier:
                        cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).strftime("%Y-%m-%d")
                        identifier = f"{identifier} created:>{cutoff}"

                    issues = await self._search_issues(client, identifier, limit)

                results: list[CollectedPost] = []
                for issue in issues:
                    # Skip PRs
                    if issue.get("pull_request"):
                        continue

                    # Cross-source dedup
                    node_id = issue.get("node_id", issue.get("id", ""))
                    if str(node_id) in self._seen_ids:
                        continue
                    self._seen_ids.add(str(node_id))

                    reactions = issue.get("reactions", {})
                    plus_one = reactions.get("+1", 0)

                    if plus_one < min_reactions:
                        continue

                    title = issue.get("title", "")
                    body = issue.get("body") or ""
                    filter_text = f"{title} {body}"

                    if self._filter and not self._filter.should_keep(filter_text):
                        continue

                    # Fetch comments if requested
                    raw_comments = []
                    if fetch_comments and issue.get("comments", 0) > 0:
                        if issue.get("url"):
                            comments_url = issue["url"] + "/comments"
                        else:
                            repo_name = repo_meta.get("full_name", "")
                            comments_url = f"{GITHUB_API}/repos/{repo_name}/issues/{issue['number']}/comments"

                        raw_comments = await self._fetch_issue_comments(
                            client, comments_url, max_comments
                        )
                        await asyncio.sleep(0.1)

                    me_too = self._count_me_too(raw_comments)
                    days = self._days_open(
                        issue.get("created_at", ""),
                        issue.get("closed_at"),
                    )
                    eyes = reactions.get("eyes", 0)
                    has_assignee = bool(issue.get("assignees"))

                    score = self._compute_score(plus_one, days, me_too, eyes, has_assignee)

                    top_comments = [
                        {
                            "author": c.get("user", {}).get("login", "") if c.get("user") else "",
                            "body": c.get("body", "")[:500],
                            "score": c.get("reactions", {}).get("+1", 0),
                        }
                        for c in raw_comments[:max_comments]
                    ]

                    labels = [lb["name"] for lb in issue.get("labels", [])]
                    community = repo_meta.get("full_name", "github/global")

                    try:
                        posted_at = datetime.fromisoformat(
                            issue["created_at"].replace("Z", "+00:00")
                        ).timestamp()
                    except (ValueError, KeyError):
                        posted_at = 0.0

                    results.append(
                        CollectedPost(
                            source="github",
                            source_id=f"gh_{issue.get('node_id', issue.get('id', ''))}",
                            community=community,
                            language="en",
                            title=title,
                            content=body[:3000] if body else "",
                            top_comments=top_comments,
                            url=issue.get("html_url", ""),
                            score=score,
                            num_comments=issue.get("comments", 0),
                            author=issue.get("user", {}).get("login", "") if issue.get("user") else "",
                            posted_at=posted_at,
                            metadata_extra={
                                "issue_number": issue.get("number"),
                                "state": issue.get("state"),
                                "repo_full_name": community,
                                "repo_stars": repo_meta.get("stargazers_count", 0),
                                "labels": labels,
                                "reactions": dict(reactions),
                                "days_open": days,
                                "assignees_count": len(issue.get("assignees", [])),
                                "author_association": issue.get("author_association", ""),
                                "signal_type": source_config.get("signal_type", ""),
                                "github_item_type": "issue",
                            },
                        )
                    )

                logger.info(
                    f"GitHub/{mode}/{identifier}: {len(results)} issues collected "
                    f"(out of {len(issues)} fetched)"
                )
                return results
            finally:
                await self._release_client()

        except Exception as e:
            logger.error(f"GitHub/{identifier}: fetch failed: {e}")
            return []
