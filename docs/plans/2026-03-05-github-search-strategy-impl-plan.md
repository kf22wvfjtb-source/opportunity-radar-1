# GitHub Search Strategy Redesign — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Expand GitHub collector from 3 narrow queries to 72 queries across 4 data sources (Issues, Discussions, Repo monitoring, Trending), adding 3 new signal categories and fixing quality control defaults.

**Architecture:** The existing `GitHubCollector` gains two new collection modes (`discussion` and `trending`) alongside existing `search` and `repo_issues`. Each mode handles its own API (REST for issues/repos/trending, GraphQL for discussions). Seed config grows from 3 to ~72 source entries organized by signal type. Dedup is handled by existing DB-level `source_id` upsert.

**Tech Stack:** Python, httpx (REST), httpx (GraphQL POST), existing BaseCollector/CollectedPost pattern.

---

### Task 1: Clean up dead code and fix defaults in existing collector

**Files:**
- Modify: `backend/src/app/collectors/github_collector.py:228-237` (dead code), `:280` (body truncation), `:191` (fetch_comments default)

**Step 1: Write test for body truncation at 3000**

Add to `backend/tests/collectors/test_github_collector.py`:

```python
@pytest.mark.anyio
async def test_body_truncated_at_3000():
    """Body is truncated to 3000 chars, not 1500."""
    long_body = "I wish there was " + "x" * 5000
    issue = _make_issue(body=long_body)
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_search_resp([issue]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "test", "type": "search", "hot_limit": 50
        })

    assert len(results) == 1
    assert len(results[0].content) == 3000
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/collectors/test_github_collector.py::test_body_truncated_at_3000 -v`
Expected: FAIL — content length is 1500

**Step 3: Apply fixes to github_collector.py**

In `github_collector.py`, make these changes:

1. Change body truncation from 1500 to 3000 (line 280):
```python
# OLD
content=body[:1500] if body else "",
# NEW
content=body[:3000] if body else "",
```

2. Change fetch_comments default from False to True (line 191):
```python
# OLD
fetch_comments = source_config.get("fetch_comments", False)
# NEW
fetch_comments = source_config.get("fetch_comments", True)
```

3. Change max_comments default from 20 to 5 (line 192):
```python
# OLD
max_comments = source_config.get("max_comments_per_issue", 20)
# NEW
max_comments = source_config.get("max_comments_per_issue", 5)
```

4. Change min_reactions default from 0 to 3 (line 193):
```python
# OLD
min_reactions = source_config.get("min_reactions", 0)
# NEW
min_reactions = source_config.get("min_reactions", 3)
```

5. Clean up dead comments_url code (lines 228-231). Replace the entire comment-fetching block:
```python
# OLD (lines 227-237)
if fetch_comments and issue.get("comments", 0) > 0:
    # Build comments URL from issue URL
    comments_url = issue.get("html_url", "").replace(
        "github.com", "api.github.com/repos"
    ).replace("/issues/", "/issues/") + "/comments"
    # Actually use the API URL pattern
    if issue.get("url"):
        comments_url = issue["url"] + "/comments"
    elif "number" in issue:
        repo_name = repo_meta.get("full_name", "")
        comments_url = f"{GITHUB_API}/repos/{repo_name}/issues/{issue['number']}/comments"

# NEW
if fetch_comments and issue.get("comments", 0) > 0:
    if issue.get("url"):
        comments_url = issue["url"] + "/comments"
    else:
        repo_name = repo_meta.get("full_name", "")
        comments_url = f"{GITHUB_API}/repos/{repo_name}/issues/{issue['number']}/comments"
```

6. Add `signal_type` to metadata_extra (inside the CollectedPost constructor):
```python
metadata_extra={
    ...existing fields...,
    "github_item_type": "issue",
    "signal_type": source_config.get("signal_type", ""),
},
```

**Step 4: Run all existing tests to verify they still pass**

Run: `cd backend && python -m pytest tests/collectors/test_github_collector.py -v`
Expected: ALL PASS (some tests may need adjusting for new defaults)

Note: The `test_search_mode_basic` test currently sets `fetch_comments=True` explicitly, so it should still pass. The `test_composite_score_calculation` test does NOT set `fetch_comments`, so with the new default of `True`, it will attempt to fetch comments. Check and fix any broken tests by explicitly setting `fetch_comments=False` where tests don't mock comment endpoints properly.

**Step 5: Commit**

```bash
git add backend/src/app/collectors/github_collector.py backend/tests/collectors/test_github_collector.py
git commit -m "refactor: clean up github collector defaults and dead code

- Body truncation 1500→3000
- fetch_comments default True, max_comments default 5
- min_reactions default 3
- Remove dead comments_url construction code
- Add signal_type to metadata_extra"
```

---

### Task 2: Add Discussion search mode (GraphQL)

**Files:**
- Modify: `backend/src/app/collectors/github_collector.py` (add `_search_discussions` method and `discussion` mode to `collect`)
- Create: `backend/tests/collectors/test_github_discussions.py`

**Step 1: Write the failing test**

Create `backend/tests/collectors/test_github_discussions.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.github_collector import GitHubCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf():
    return KeywordFilter(
        positive=["wish there was"],
        negative=["hiring"],
    )


def _make_discussion_graphql_response(discussions):
    """Build a GraphQL search response."""
    nodes = []
    for d in discussions:
        nodes.append({
            "id": d.get("id", "D_abc123"),
            "number": d.get("number", 1),
            "title": d.get("title", "Feature discussion"),
            "body": d.get("body", "I wish there was a better way"),
            "url": d.get("url", "https://github.com/owner/repo/discussions/1"),
            "createdAt": d.get("createdAt", "2026-02-01T10:00:00Z"),
            "author": {"login": d.get("author", "user1")},
            "isAnswered": d.get("isAnswered", False),
            "comments": {"totalCount": d.get("commentCount", 5)},
            "reactionGroups": [
                {"content": "THUMBS_UP", "reactors": {"totalCount": d.get("thumbsUp", 10)}},
                {"content": "EYES", "reactors": {"totalCount": d.get("eyes", 3)}},
            ],
            "repository": {
                "nameWithOwner": d.get("repo", "owner/repo"),
                "stargazerCount": d.get("stars", 5000),
            },
            "category": {"name": d.get("category", "Ideas")},
        })
    return {
        "data": {
            "search": {
                "discussionCount": len(nodes),
                "nodes": nodes,
            }
        }
    }


@pytest.mark.anyio
async def test_discussion_mode_basic():
    """Discussion mode returns posts from GraphQL search."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = _make_discussion_graphql_response([
            {"title": "Wish there was a better CLI", "thumbsUp": 15},
        ])
        mock_resp.raise_for_status = MagicMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": '"wish there was" is:open type:discussion',
            "type": "discussion",
            "hot_limit": 40,
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "github"
    assert post.source_id.startswith("gh_")
    assert post.metadata_extra["github_item_type"] == "discussion"
    assert post.metadata_extra["is_answered"] is False
    assert post.score > 0


@pytest.mark.anyio
async def test_discussion_mode_filters_by_keyword():
    """Discussion mode respects keyword filter."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = _make_discussion_graphql_response([
            {"title": "We are hiring engineers", "body": "hiring for senior role"},
        ])
        mock_resp.raise_for_status = MagicMock()
        mock_client.post = AsyncMock(return_value=mock_resp)
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "test query type:discussion",
            "type": "discussion",
            "hot_limit": 40,
        })

    assert len(results) == 0


@pytest.mark.anyio
async def test_discussion_graphql_error_returns_empty():
    """GraphQL errors return empty list."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.post = AsyncMock(side_effect=Exception("GraphQL error"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "test type:discussion",
            "type": "discussion",
            "hot_limit": 40,
        })

    assert results == []
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/collectors/test_github_discussions.py -v`
Expected: FAIL — `discussion` mode not implemented

**Step 3: Implement `_search_discussions` in github_collector.py**

Add this constant near the top of the file (after `GITHUB_API`):

```python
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
```

Add the `_search_discussions` method to `GitHubCollector`:

```python
async def _search_discussions(
    self, client: httpx.AsyncClient, query: str, limit: int
) -> list[dict]:
    """Search discussions using GraphQL API."""
    async with self._search_semaphore:
        try:
            resp = await client.post(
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
```

Add a `_process_discussion` helper method:

```python
def _process_discussion(self, disc: dict, source_config: dict) -> CollectedPost | None:
    """Convert a GraphQL Discussion node into a CollectedPost."""
    title = disc.get("title", "")
    body = disc.get("body") or ""
    filter_text = f"{title} {body}"

    if self._filter and not self._filter.should_keep(filter_text):
        return None

    # Extract reactions from reactionGroups
    thumbs_up = 0
    eyes = 0
    for group in disc.get("reactionGroups", []):
        count = group.get("reactors", {}).get("totalCount", 0)
        if group.get("content") == "THUMBS_UP":
            thumbs_up = count
        elif group.get("content") == "EYES":
            eyes = count

    min_reactions = source_config.get("min_reactions", 3)
    if thumbs_up < min_reactions:
        return None

    repo_info = disc.get("repository", {})
    repo_name = repo_info.get("nameWithOwner", "github/discussions")
    author = disc.get("author", {})

    try:
        posted_at = datetime.fromisoformat(
            disc["createdAt"].replace("Z", "+00:00")
        ).timestamp()
    except (ValueError, KeyError):
        posted_at = 0.0

    days = self._days_open(disc.get("createdAt", ""), None)
    score = self._compute_score(thumbs_up, days, 0, eyes, False)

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
            "reactions": {"thumbs_up": thumbs_up, "eyes": eyes},
            "days_open": days,
        },
    )
```

Update the `collect` method to handle `discussion` mode. Add before the existing `if mode == "repo_issues":` block:

```python
if mode == "discussion":
    discussions = await self._search_discussions(client, identifier, limit)
    results = []
    for disc in discussions:
        post = self._process_discussion(disc, source_config)
        if post:
            results.append(post)
    logger.info(
        f"GitHub/discussion/{identifier[:50]}: {len(results)} discussions collected "
        f"(out of {len(discussions)} fetched)"
    )
    return results
```

**Step 4: Run tests to verify they pass**

Run: `cd backend && python -m pytest tests/collectors/test_github_discussions.py tests/collectors/test_github_collector.py -v`
Expected: ALL PASS

**Step 5: Commit**

```bash
git add backend/src/app/collectors/github_collector.py backend/tests/collectors/test_github_discussions.py
git commit -m "feat: add GitHub Discussions search via GraphQL

New 'discussion' mode in GitHubCollector uses GraphQL search API
to find discussions matching opportunity signal queries."
```

---

### Task 3: Add Trending Repos search mode

**Files:**
- Modify: `backend/src/app/collectors/github_collector.py` (add `_search_trending_repos` and `trending` mode)
- Create: `backend/tests/collectors/test_github_trending.py`

**Step 1: Write the failing test**

Create `backend/tests/collectors/test_github_trending.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.collectors.github_collector import GitHubCollector
from app.collectors.keyword_filter import KeywordFilter


def _kf():
    return KeywordFilter(positive=[], negative=["hiring"])


def _make_repo(
    node_id="R_abc123",
    full_name="cool-dev/new-tool",
    description="A developer tool that replaces X",
    html_url="https://github.com/cool-dev/new-tool",
    created_at="2026-02-15T10:00:00Z",
    stargazers_count=250,
    forks_count=30,
    language="Python",
    topics=None,
    owner_login="cool-dev",
):
    return {
        "node_id": node_id,
        "full_name": full_name,
        "name": full_name.split("/")[-1],
        "description": description,
        "html_url": html_url,
        "created_at": created_at,
        "stargazers_count": stargazers_count,
        "forks_count": forks_count,
        "language": language,
        "topics": topics or ["developer-tools", "cli"],
        "owner": {"login": owner_login},
    }


def _mock_repo_search_resp(items, total_count=None):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "total_count": total_count or len(items),
        "incomplete_results": False,
        "items": items,
    }
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.anyio
async def test_trending_mode_basic():
    """Trending mode returns repos as CollectedPosts."""
    repo = _make_repo()
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=_mock_repo_search_resp([repo]))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "created:>2026-02-01 stars:>100",
            "type": "trending",
            "hot_limit": 30,
        })

    assert len(results) == 1
    post = results[0]
    assert post.source == "github"
    assert post.source_id == "gh_R_abc123"
    assert post.metadata_extra["github_item_type"] == "trending_repo"
    assert post.metadata_extra["repo_stars"] == 250
    assert post.metadata_extra["topics"] == ["developer-tools", "cli"]
    assert post.score == 250  # score = stars for trending repos


@pytest.mark.anyio
async def test_trending_mode_error_returns_empty():
    """Trending search errors return empty list."""
    collector = GitHubCollector(token="test-token", keyword_filter=_kf())

    with patch("app.collectors.github_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("timeout"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "stars:>100",
            "type": "trending",
            "hot_limit": 30,
        })

    assert results == []
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/collectors/test_github_trending.py -v`
Expected: FAIL — `trending` mode not implemented

**Step 3: Implement trending mode**

Add `_search_trending_repos` method to `GitHubCollector`:

```python
async def _search_trending_repos(
    self, client: httpx.AsyncClient, query: str, limit: int
) -> list[dict]:
    """Search repositories using GitHub Search API (for trending detection)."""
    async with self._search_semaphore:
        try:
            resp = await client.get(
                f"{GITHUB_API}/search/repositories",
                params={"q": query, "per_page": min(limit, 100), "sort": "stars", "order": "desc"},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json().get("items", [])
        except Exception as e:
            logger.error(f"GitHub trending repos search error: {e}")
            return []
```

Add trending mode handling in `collect`, alongside the `discussion` block:

```python
if mode == "trending":
    repos = await self._search_trending_repos(client, identifier, limit)
    results = []
    for repo in repos:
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
```

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/collectors/test_github_trending.py tests/collectors/test_github_collector.py -v`
Expected: ALL PASS

**Step 5: Commit**

```bash
git add backend/src/app/collectors/github_collector.py backend/tests/collectors/test_github_trending.py
git commit -m "feat: add GitHub trending repos search mode

New 'trending' mode uses /search/repositories to find recently
created, fast-growing repos as trend signals."
```

---

### Task 4: Update seed config with full 72-query strategy

**Files:**
- Modify: `backend/src/app/services/seed.py` (replace `GITHUB_SOURCES`)
- Modify: `backend/tests/services/test_seed.py` (update expected count)

**Step 1: Replace GITHUB_SOURCES in seed.py**

Replace the `GITHUB_SOURCES` block (lines 99-103) with the full query set. The config follows the pattern from the design doc. Key configs per signal type:

```python
# ── GitHub ────────────────────────────────────────────────────────────────────

_GH_DEMAND = {"type": "search", "hot_limit": 60, "min_reactions": 0, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "demand_gap"}
_GH_ALT = {"type": "search", "hot_limit": 50, "min_reactions": 2, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "alternative"}
_GH_WORK = {"type": "search", "hot_limit": 40, "min_reactions": 2, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "workaround"}
_GH_ABANDONED = {"type": "search", "hot_limit": 40, "min_reactions": 3, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "abandoned"}
_GH_INTEG = {"type": "search", "hot_limit": 40, "min_reactions": 3, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "integration"}
_GH_FEAT = {"type": "search", "hot_limit": 80, "min_reactions": 5, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "feature_gap"}
_GH_UNRESOLVED = {"type": "search", "hot_limit": 60, "min_reactions": 10, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "unresolved_pain"}
_GH_TREND_ISSUE = {"type": "search", "hot_limit": 60, "min_reactions": 3, "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "trending"}
_GH_DISC = {"type": "discussion", "hot_limit": 40, "min_reactions": 0, "signal_type": "discussion"}
_GH_REPO = {"type": "repo_issues", "hot_limit": 30, "state": "open", "fetch_comments": True, "max_comments_per_issue": 5, "signal_type": "repo_monitor"}
_GH_TREND_REPO = {"type": "trending", "hot_limit": 30, "signal_type": "trending_repo"}

GITHUB_SOURCES = [
    # ── Signal Type 1: Demand Gap ─────────────────────────────────────────────
    {"platform": "github", "name": "GH Demand: Build Requests", "identifier": '"someone should build" OR "someone should make" OR "someone should create" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Can Someone Build", "identifier": '"can someone build" OR "can someone make" OR "can someone create" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: There Should Be", "identifier": '"there should be" OR "if only there was" OR "if only there were" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Wish There Was", "identifier": '"wish there was" OR "wish there were" OR "would love a" OR "would love to have" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Would Be Nice", "identifier": '"it would be nice" OR "it would be great" OR "it would be awesome" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Dream Feature", "identifier": '"dream feature" OR "killer feature" OR "missing feature" OR "sorely needed" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Looking For Tool", "identifier": '"looking for a tool" OR "looking for a library" OR "looking for a solution" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Is There A Tool", "identifier": '"is there a tool" OR "is there a library" OR "is there a way" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Any Tool For", "identifier": '"any tool for" OR "any solution for" OR "any library for" OR "recommend a tool" is:issue is:open', "tier": 2, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Can't Find", "identifier": '"can\'t find a good" OR "can\'t find any" OR "no good solution" OR "nothing works" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Been Searching", "identifier": '"been searching for" OR "been looking for" OR "does anyone know of" is:issue is:open', "tier": 2, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: I Need", "identifier": '"I need a" OR "we need a" OR "badly need" OR "desperately need" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Why Is There No", "identifier": '"why is there no" OR "why isn\'t there" OR "why doesn\'t" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Would Pay", "identifier": '"would pay for" OR "would pay to" OR "shut up and take my money" OR "take my money" is:issue is:open', "tier": 1, "config": {**_GH_DEMAND}},
    {"platform": "github", "name": "GH Demand: Willing To Pay", "identifier": '"worth paying" OR "willing to pay" OR "happy to pay" is:issue is:open', "tier": 2, "config": {**_GH_DEMAND}},

    # ── Signal Type 2: Alternative Demand ─────────────────────────────────────
    {"platform": "github", "name": "GH Alt: Alternative To", "identifier": '"alternative to" OR "replacement for" OR "instead of" OR "migrate from" is:issue is:open', "tier": 1, "config": {**_GH_ALT}},
    {"platform": "github", "name": "GH Alt: Switching From", "identifier": '"moved away from" OR "switching from" OR "ditched" OR "dropped" is:issue is:open', "tier": 2, "config": {**_GH_ALT}},
    {"platform": "github", "name": "GH Alt: Too Expensive", "identifier": '"too expensive" OR "too slow" OR "too complex" OR "too bloated" is:issue is:open', "tier": 1, "config": {**_GH_ALT}},
    {"platform": "github", "name": "GH Alt: Frustrated With", "identifier": '"frustrated with" OR "fed up with" OR "tired of" OR "hate using" is:issue is:open', "tier": 1, "config": {**_GH_ALT}},
    {"platform": "github", "name": "GH Alt: Horrible Experience", "identifier": '"horrible experience" OR "terrible experience" OR "nightmare" OR "waste of time" is:issue is:open', "tier": 2, "config": {**_GH_ALT}},
    {"platform": "github", "name": "GH Alt: Deal Breaker", "identifier": '"deal breaker" OR "showstopper" OR "unusable" OR "broken workflow" is:issue is:open', "tier": 2, "config": {**_GH_ALT}},

    # ── Signal Type 3: Workaround Signals ─────────────────────────────────────
    {"platform": "github", "name": "GH Workaround: Current Workaround", "identifier": '"as a workaround" OR "my workaround" OR "current workaround" OR "ugly workaround" is:issue is:open', "tier": 1, "config": {**_GH_WORK}},
    {"platform": "github", "name": "GH Workaround: Hack Around", "identifier": '"hack around" OR "monkey patch" OR "band-aid" OR "temporary fix" is:issue is:open', "tier": 2, "config": {**_GH_WORK}},
    {"platform": "github", "name": "GH Workaround: Had To Build", "identifier": '"I ended up writing" OR "I ended up building" OR "had to write my own" is:issue is:open', "tier": 1, "config": {**_GH_WORK}},
    {"platform": "github", "name": "GH Workaround: Manual Process", "identifier": '"manually doing" OR "manual process" OR "manually run" OR "manually copy" is:issue is:open', "tier": 2, "config": {**_GH_WORK}},

    # ── Signal Type 4: Abandoned/Dead Tools ───────────────────────────────────
    {"platform": "github", "name": "GH Abandoned: Deprecated", "identifier": '"is deprecated" OR "is abandoned" OR "is unmaintained" OR "no longer maintained" is:issue is:open', "tier": 1, "config": {**_GH_ABANDONED}},
    {"platform": "github", "name": "GH Abandoned: Project Dead", "identifier": '"project is dead" OR "repo is dead" OR "seems dead" OR "not maintained" is:issue is:open', "tier": 2, "config": {**_GH_ABANDONED}},
    {"platform": "github", "name": "GH Abandoned: Need Replacement", "identifier": '"looking for replacement" OR "need to migrate" OR "forced to switch" is:issue is:open', "tier": 1, "config": {**_GH_ABANDONED}},

    # ── Signal Type 5: Integration/Automation Gap ─────────────────────────────
    {"platform": "github", "name": "GH Integration: No Integration", "identifier": '"doesn\'t integrate" OR "no integration" OR "integrate with" OR "connect to" is:issue is:open reactions:>3', "tier": 2, "config": {**_GH_INTEG}},
    {"platform": "github", "name": "GH Integration: Automate", "identifier": '"automate" OR "automation" OR "repetitive task" OR "tedious process" is:issue is:open reactions:>5', "tier": 2, "config": {**_GH_INTEG}},

    # ── Signal Type 6: Feature Gap (label-based) ─────────────────────────────
    {"platform": "github", "name": "GH Feature: feature-request", "identifier": "label:feature-request is:issue is:open reactions:>5", "tier": 1, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: feature request (quoted)", "identifier": 'label:"feature request" is:issue is:open reactions:>5', "tier": 1, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: enhancement", "identifier": "label:enhancement is:issue is:open reactions:>10", "tier": 1, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: proposal", "identifier": "label:proposal is:issue is:open reactions:>5", "tier": 1, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: suggestion", "identifier": "label:suggestion is:issue is:open reactions:>5", "tier": 2, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: idea", "identifier": "label:idea is:issue is:open reactions:>5", "tier": 2, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: rfc", "identifier": "label:rfc is:issue is:open reactions:>5", "tier": 2, "config": {**_GH_FEAT}},
    {"platform": "github", "name": "GH Feature: help wanted", "identifier": 'label:"help wanted" is:issue is:open reactions:>3', "tier": 1, "config": {**_GH_FEAT}},

    # ── Signal Type 7: Unresolved Pain ────────────────────────────────────────
    {"platform": "github", "name": "GH Unresolved: High Reactions No Assignee", "identifier": "is:issue is:open reactions:>20 no:assignee", "tier": 1, "config": {**_GH_UNRESOLVED}},
    {"platform": "github", "name": "GH Unresolved: Many Comments No Assignee", "identifier": "is:issue is:open comments:>30 no:assignee reactions:>5", "tier": 1, "config": {**_GH_UNRESOLVED}},
    {"platform": "github", "name": "GH Unresolved: High Interactions", "identifier": "is:issue is:open interactions:>50", "tier": 2, "config": {**_GH_UNRESOLVED}},

    # ── Signal Type 8: Trending Issues ────────────────────────────────────────
    # Note: {recent_30d} and {recent_7d} are dynamic — the collector auto-injects
    # created:> via _search_issues if not present, but these override with tighter windows.
    # These use literal dates that must be updated by the pipeline or use the auto-inject.
    {"platform": "github", "name": "GH Trending: Recent High Reactions", "identifier": "is:issue is:open reactions:>5", "tier": 1, "config": {**_GH_TREND_ISSUE, "max_age_days": 30}},
    {"platform": "github", "name": "GH Trending: Recent Enhancement", "identifier": "label:enhancement is:issue is:open reactions:>3", "tier": 2, "config": {**_GH_TREND_ISSUE, "max_age_days": 30}},

    # ── Discussions (GraphQL) ─────────────────────────────────────────────────
    {"platform": "github", "name": "GH Disc: Wish There Was", "identifier": '"wish there was" OR "looking for" OR "anyone know of" is:open', "tier": 1, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Someone Should Build", "identifier": '"someone should build" OR "can someone make" OR "is there a tool" is:open', "tier": 1, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Need / No Solution", "identifier": '"I need" OR "we need" OR "badly need" OR "no good solution" is:open', "tier": 1, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Alternative To", "identifier": '"alternative to" OR "replacement for" OR "switching from" is:open', "tier": 1, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Too Slow/Expensive", "identifier": '"too slow" OR "too expensive" OR "too complex" OR "frustrated" is:open', "tier": 2, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Feature Request", "identifier": '"feature request" OR "proposal" OR "would be nice" is:open', "tier": 1, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Would Be Great", "identifier": '"it would be great" OR "it would be awesome" OR "dream feature" is:open', "tier": 2, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Pain & Workaround", "identifier": '"pain point" OR "workaround" OR "hack around" OR "ugly solution" is:open', "tier": 1, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Struggling With", "identifier": '"struggling with" OR "can\'t figure out" OR "spent hours" is:open', "tier": 2, "config": {**_GH_DISC}},
    {"platform": "github", "name": "GH Disc: Unanswered Questions", "identifier": '"how do I" OR "how to" OR "is it possible" is:unanswered reactions:>3', "tier": 2, "config": {**_GH_DISC}},

    # ── Repo Issues (monitored projects) ──────────────────────────────────────
    {"platform": "github", "name": "GH Repo: next.js", "identifier": "vercel/next.js", "tier": 1, "config": {**_GH_REPO, "labels": "enhancement,feature request"}},
    {"platform": "github", "name": "GH Repo: react", "identifier": "facebook/react", "tier": 1, "config": {**_GH_REPO, "labels": "Type: Enhancement"}},
    {"platform": "github", "name": "GH Repo: svelte", "identifier": "sveltejs/svelte", "tier": 2, "config": {**_GH_REPO, "labels": "feature request"}},
    {"platform": "github", "name": "GH Repo: fastapi", "identifier": "tiangolo/fastapi", "tier": 2, "config": {**_GH_REPO, "labels": "feature"}},
    {"platform": "github", "name": "GH Repo: golang/go", "identifier": "golang/go", "tier": 2, "config": {**_GH_REPO, "labels": "FeatureRequest,Proposal"}},
    {"platform": "github", "name": "GH Repo: vscode", "identifier": "microsoft/vscode", "tier": 1, "config": {**_GH_REPO, "labels": "feature-request"}},
    {"platform": "github", "name": "GH Repo: neovim", "identifier": "neovim/neovim", "tier": 2, "config": {**_GH_REPO, "labels": "enhancement"}},
    {"platform": "github", "name": "GH Repo: langchain", "identifier": "langchain-ai/langchain", "tier": 1, "config": {**_GH_REPO, "labels": "enhancement"}},
    {"platform": "github", "name": "GH Repo: ollama", "identifier": "ollama/ollama", "tier": 1, "config": {**_GH_REPO, "labels": "feature request"}},
    {"platform": "github", "name": "GH Repo: supabase", "identifier": "supabase/supabase", "tier": 2, "config": {**_GH_REPO, "labels": "enhancement"}},
    {"platform": "github", "name": "GH Repo: docker compose", "identifier": "docker/compose", "tier": 2, "config": {**_GH_REPO, "labels": "enhancement"}},
    {"platform": "github", "name": "GH Repo: kubernetes", "identifier": "kubernetes/kubernetes", "tier": 2, "config": {**_GH_REPO, "labels": "kind/feature"}},

    # ── Trending Repos ────────────────────────────────────────────────────────
    {"platform": "github", "name": "GH Trending: New High Stars", "identifier": "stars:>100", "tier": 1, "config": {**_GH_TREND_REPO, "max_age_days": 30}},
    {"platform": "github", "name": "GH Trending: Very New Stars", "identifier": "stars:>50", "tier": 2, "config": {**_GH_TREND_REPO, "max_age_days": 7}},
    {"platform": "github", "name": "GH Trending: Alternatives", "identifier": "topic:alternative stars:>50", "tier": 2, "config": {**_GH_TREND_REPO}},
    {"platform": "github", "name": "GH Trending: Dev Tools", "identifier": '"developer tool" OR "dev tool" OR "CLI tool" stars:>30', "tier": 2, "config": {**_GH_TREND_REPO, "max_age_days": 30}},
]
```

**Step 2: Handle `max_age_days` in the collector**

In `github_collector.py`, update `_search_issues` to respect `max_age_days` from source_config. This requires passing source_config to `_search_issues`, or handling it in `collect` before calling `_search_issues`.

The simplest approach: in `collect`, before calling `_search_issues`, if `source_config` has `max_age_days`, inject `created:>` into the identifier:

```python
# In collect(), before dispatching to modes:
max_age_days = source_config.get("max_age_days")
if max_age_days and "created:" not in identifier:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).strftime("%Y-%m-%d")
    identifier = f"{identifier} created:>{cutoff}"
```

Do the same for trending mode's `_search_trending_repos`:

```python
# In collect(), for trending mode:
if mode == "trending":
    max_age_days = source_config.get("max_age_days")
    if max_age_days and "created:" not in identifier:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=max_age_days)).strftime("%Y-%m-%d")
        identifier = f"{identifier} created:>{cutoff}"
    repos = await self._search_trending_repos(client, identifier, limit)
    ...
```

**Step 3: Update test_seed.py**

Read the current test to find what assertions need updating (likely a count of github sources).

**Step 4: Run tests**

Run: `cd backend && python -m pytest tests/services/test_seed.py tests/collectors/test_github_collector.py tests/collectors/test_github_discussions.py tests/collectors/test_github_trending.py -v`
Expected: ALL PASS

**Step 5: Commit**

```bash
git add backend/src/app/services/seed.py backend/src/app/collectors/github_collector.py backend/tests/services/test_seed.py
git commit -m "feat: expand GitHub sources from 3 to 72 queries

8 signal types: demand_gap, alternative, workaround, abandoned,
integration, feature_gap, unresolved_pain, trending.
4 data sources: Issues search, Discussions, Repo monitoring, Trending repos.
Add max_age_days support for time-bounded searches."
```

---

### Task 5: Update pipeline_factory and run full test suite

**Files:**
- Verify: `backend/src/app/services/pipeline_factory.py` (no changes needed — GitHubCollector init is unchanged)
- Run: Full test suite

**Step 1: Verify pipeline_factory needs no changes**

The `GitHubCollector` constructor signature is unchanged (`token`, `keyword_filter`). The new modes (`discussion`, `trending`) are driven by `source_config["type"]` which comes from the seed data. No factory changes needed.

**Step 2: Run full test suite**

Run: `cd backend && python -m pytest tests/ -v`
Expected: ALL PASS

**Step 3: Commit (if any test fixes were needed)**

```bash
git commit -m "test: fix tests for updated github collector defaults"
```

---

### Task 6: Create live test script

**Files:**
- Create: `backend/scripts/test_github_live.py`

**Step 1: Write the live test script**

```python
"""Live test for GitHub collector — run with a real GITHUB_TOKEN.

Usage: cd backend && python scripts/test_github_live.py
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from app.collectors.github_collector import GitHubCollector
from app.collectors.keyword_filter import KeywordFilter


async def main():
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print("WARNING: No GITHUB_TOKEN set — rate limit will be 60 req/hr")

    kf = KeywordFilter(
        positive=["wish there was", "someone should build", "frustrated"],
        negative=["hiring", "job posting"],
    )
    collector = GitHubCollector(token=token, keyword_filter=kf)

    test_cases = [
        # Issues search
        {"name": "Demand Gap", "config": {
            "identifier": '"someone should build" OR "wish there was" is:issue is:open',
            "type": "search", "hot_limit": 5, "min_reactions": 0, "fetch_comments": True, "max_comments_per_issue": 3,
        }},
        {"name": "Feature Gap (label)", "config": {
            "identifier": "label:feature-request is:issue is:open reactions:>5",
            "type": "search", "hot_limit": 5, "min_reactions": 5,
        }},
        # Discussion
        {"name": "Discussion", "config": {
            "identifier": '"wish there was" OR "looking for" is:open',
            "type": "discussion", "hot_limit": 5, "min_reactions": 0,
        }},
        # Repo issues
        {"name": "Repo: vscode", "config": {
            "identifier": "microsoft/vscode",
            "type": "repo_issues", "hot_limit": 5, "labels": "feature-request",
        }},
        # Trending
        {"name": "Trending repos", "config": {
            "identifier": "stars:>100",
            "type": "trending", "hot_limit": 5, "max_age_days": 30,
        }},
    ]

    for tc in test_cases:
        print(f"\n{'='*60}")
        print(f"  {tc['name']}")
        print(f"{'='*60}")
        try:
            results = await collector.collect(tc["config"])
            print(f"  Results: {len(results)}")
            for i, r in enumerate(results[:3]):
                print(f"\n  [{i+1}] {r.title[:80]}")
                print(f"      URL: {r.url}")
                print(f"      Score: {r.score} | Comments: {r.num_comments}")
                print(f"      Type: {r.metadata_extra.get('github_item_type')}")
                if r.top_comments:
                    print(f"      Top comment: {r.top_comments[0]['body'][:100]}...")
        except Exception as e:
            print(f"  ERROR: {e}")


if __name__ == "__main__":
    asyncio.run(main())
```

**Step 2: Run (manual, requires token)**

Run: `cd backend && GITHUB_TOKEN=$GITHUB_TOKEN python scripts/test_github_live.py`

Verify each mode returns results and the data looks reasonable.

**Step 3: Commit**

```bash
git add backend/scripts/test_github_live.py
git commit -m "test: add live test script for github collector (all 4 modes)"
```
