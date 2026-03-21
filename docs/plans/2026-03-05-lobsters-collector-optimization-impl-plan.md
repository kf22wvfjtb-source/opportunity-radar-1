# Lobsters Collector Optimization Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix broken comment extraction, add timeliness filtering, and update seed config for the Lobsters collector.

**Architecture:** Add a `_fetch_detail()` method for concurrent detail endpoint fetching (`/s/{short_id}.json`). Restructure `collect()` to: fetch list pages → filter by age → fetch details concurrently → build posts with real comments. Follow the HN collector's `Semaphore` pattern.

**Tech Stack:** Python asyncio, httpx, pytest (AsyncMock)

---

### Task 1: Update test helpers for detail endpoint mocking

**Files:**
- Modify: `backend/tests/collectors/test_lobsters_collector.py`

The existing `_make_story()` helper creates stories with a `comments` field inline — this matches the **detail** endpoint format. For the new flow we need two shapes: list-endpoint stories (no `comments` key, `submitter_user` is a string) and detail-endpoint stories (has `comments` key, `submitter_user` is a string too — confirmed from live API).

**Step 1: Add `_make_list_story` helper and update `_make_story`**

Add a new helper that produces a list-endpoint story (no `comments` key), and rename the existing helper's role to be the detail-endpoint shape.

```python
def _make_list_story(
    short_id="abc123",
    title="Why debugging is painful",
    description="A look at common debugging frustrations.",
    url="https://example.com/article",
    score=25,
    flags=0,
    comment_count=8,
    tags=None,
    created_at="2026-03-01T10:00:00.000-06:00",
    submitter_user="devuser",
) -> dict:
    """Story as returned by list endpoints (/hottest.json, /t/{tag}.json).
    No 'comments' key. submitter_user is a plain string."""
    return {
        "short_id": short_id,
        "short_id_url": f"https://lobste.rs/s/{short_id}",
        "created_at": created_at,
        "title": title,
        "url": url,
        "score": score,
        "flags": flags,
        "comment_count": comment_count,
        "description": description,
        "description_plain": description,
        "comments_url": f"https://lobste.rs/s/{short_id}/why_debugging_is_painful",
        "submitter_user": submitter_user,
        "user_is_author": False,
        "tags": tags or ["debugging", "practices"],
    }


def _make_detail_story(
    short_id="abc123",
    title="Why debugging is painful",
    description="A look at common debugging frustrations.",
    url="https://example.com/article",
    score=25,
    flags=0,
    comment_count=8,
    tags=None,
    created_at="2026-03-01T10:00:00.000-06:00",
    submitter_user="devuser",
    comments=None,
) -> dict:
    """Story as returned by detail endpoint (/s/{short_id}.json).
    Includes 'comments' array. submitter_user is still a plain string."""
    base = _make_list_story(
        short_id=short_id, title=title, description=description,
        url=url, score=score, flags=flags, comment_count=comment_count,
        tags=tags, created_at=created_at, submitter_user=submitter_user,
    )
    base["comments"] = comments or []
    return base
```

**Step 2: Run existing tests — they should fail**

Run: `cd backend && python -m pytest tests/collectors/test_lobsters_collector.py -v`
Expected: Tests still pass at this point (we only added helpers, haven't changed the old `_make_story` yet). We'll update test call sites in Task 3.

**Step 3: Commit**

```
git add backend/tests/collectors/test_lobsters_collector.py
git commit -m "test: add list/detail story helpers for Lobsters tests"
```

---

### Task 2: Implement `_fetch_detail` and `max_age_hours` in collector

**Files:**
- Modify: `backend/src/app/collectors/lobsters_collector.py`

**Step 1: Add `_fetch_detail` method**

Add after the existing `_extract_comments` method (after line 54):

```python
async def _fetch_detail(
    self, client: httpx.AsyncClient, short_id: str
) -> dict | None:
    """Fetch story detail with comments from /s/{short_id}.json."""
    try:
        resp = await client.get(
            f"{LOBSTERS_BASE}/s/{short_id}.json",
            headers={"User-Agent": "OpportunityRadar/0.1"},
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.debug(f"Lobsters detail fetch failed for {short_id}: {e}")
        return None
```

**Step 2: Rewrite `collect()` method**

Replace the entire `collect()` method with the new flow:

```python
async def collect(self, source_config: dict) -> list[CollectedPost]:
    identifier = source_config["identifier"]
    limit = source_config.get("hot_limit", 50)
    pages = source_config.get("pages", 1)
    min_score = source_config.get("min_score", 0)
    max_comments = source_config.get("max_comments_per_story", 15)
    min_comment_score = source_config.get("min_comment_score", 1)
    max_age_hours = source_config.get("max_age_hours", 0)

    base_url = self._build_url(identifier)
    all_stories: list[dict] = []

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Phase 1: Fetch list pages
            for page in range(1, pages + 1):
                resp = await client.get(
                    base_url,
                    params={"page": page},
                    headers={"User-Agent": "OpportunityRadar/0.1"},
                )
                resp.raise_for_status()
                stories = resp.json()
                if not stories:
                    break
                all_stories.extend(stories)
                if len(all_stories) >= limit:
                    break
                if page < pages:
                    await asyncio.sleep(1.5)

            all_stories = all_stories[:limit]

            # Phase 2: Pre-filter (score, age, keywords) before detail fetch
            now = datetime.now().timestamp()
            candidates: list[dict] = []
            for story in all_stories:
                if story.get("score", 0) < min_score:
                    continue

                if max_age_hours:
                    try:
                        posted_at = datetime.fromisoformat(
                            story["created_at"]
                        ).timestamp()
                        if (now - posted_at) / 3600 > max_age_hours:
                            continue
                    except (ValueError, KeyError):
                        pass

                title = story.get("title", "")
                description = story.get("description", "")
                if self._filter and not self._filter.should_keep(
                    f"{title} {description}"
                ):
                    continue

                candidates.append(story)

            # Phase 3: Fetch details concurrently for comments
            semaphore = asyncio.Semaphore(5)

            async def _fetch_with_sem(short_id: str) -> dict | None:
                async with semaphore:
                    return await self._fetch_detail(client, short_id)

            detail_tasks = [
                _fetch_with_sem(s["short_id"]) for s in candidates
            ]
            details = await asyncio.gather(*detail_tasks)

            # Phase 4: Build results
            results: list[CollectedPost] = []
            for story, detail in zip(candidates, details):
                comments_raw = (
                    detail.get("comments", []) if detail else []
                )
                comments = self._extract_comments(
                    comments_raw, max_comments, min_comment_score
                )

                try:
                    posted_at = datetime.fromisoformat(
                        story["created_at"]
                    ).timestamp()
                except (ValueError, KeyError):
                    posted_at = 0.0

                author = str(story.get("submitter_user", ""))
                tags = story.get("tags", [])

                results.append(
                    CollectedPost(
                        source="lobsters",
                        source_id=f"lobsters_{story['short_id']}",
                        community=",".join(tags),
                        language="en",
                        title=story.get("title", ""),
                        content=story.get("description", ""),
                        top_comments=comments,
                        url=story.get(
                            "comments_url",
                            story.get("short_id_url", ""),
                        ),
                        score=story.get("score", 0),
                        num_comments=story.get("comment_count", 0),
                        author=author,
                        posted_at=posted_at,
                        metadata_extra={
                            "tags": tags,
                            "flags": story.get("flags", 0),
                        },
                    ),
                )

    except Exception as e:
        logger.error(f"Lobsters/{identifier}: fetch failed: {e}")
        return []

    logger.info(
        f"Lobsters/{identifier}: {len(results)} stories collected "
        f"(out of {len(all_stories)} fetched, "
        f"{len(candidates)} passed pre-filter)"
    )
    return results
```

Key changes from original:
- `max_age_hours` config read and pre-filter
- Pre-filtering before detail fetch (avoids wasting requests on posts we'll discard)
- Concurrent `_fetch_detail` with `Semaphore(5)`
- Comments now come from detail response, not from list response
- Removed dead `submitter_user` dict branch (it's always a string)
- Removed `submitter_karma` from metadata (always 0 from both endpoints)
- `try/except` wraps the entire `async with` block so detail fetch failures are caught

**Step 3: Run tests — they should fail**

Run: `cd backend && python -m pytest tests/collectors/test_lobsters_collector.py -v`
Expected: Most tests fail because mock setup doesn't account for detail endpoint calls.

**Step 4: Commit**

```
git add backend/src/app/collectors/lobsters_collector.py
git commit -m "feat: add detail fetching and age filter to Lobsters collector"
```

---

### Task 3: Update all existing tests for new collect() flow

**Files:**
- Modify: `backend/tests/collectors/test_lobsters_collector.py`

The mock setup needs to handle two types of GET calls on the same client:
1. List endpoint: `https://lobste.rs/hottest.json?page=1` → returns `[story, ...]`
2. Detail endpoint: `https://lobste.rs/s/{short_id}.json` → returns single story with comments

We'll use a URL-routing mock function.

**Step 1: Add a mock client builder helper**

```python
def _build_mock_client(list_stories: list[dict], detail_map: dict[str, dict] | None = None):
    """Build a mock httpx client that routes list vs detail endpoints.

    list_stories: stories returned by list endpoint (any page).
    detail_map: {short_id: detail_story_dict}. If None, auto-builds
                from list_stories with empty comments.
    """
    if detail_map is None:
        detail_map = {
            s["short_id"]: _make_detail_story(
                short_id=s["short_id"],
                title=s.get("title", ""),
                description=s.get("description", ""),
                score=s.get("score", 0),
                comment_count=s.get("comment_count", 0),
                tags=s.get("tags"),
                created_at=s.get("created_at", "2026-03-01T10:00:00.000-06:00"),
            )
            for s in list_stories
        }

    async def mock_get(url, **kwargs):
        url_str = str(url)
        # Detail endpoint: /s/{short_id}.json
        if "/s/" in url_str and url_str.endswith(".json"):
            short_id = url_str.split("/s/")[1].replace(".json", "")
            if short_id in detail_map:
                return _mock_resp(detail_map[short_id])
            return _mock_resp({}, status_code=404)
        # List endpoint
        return _mock_resp(list_stories)

    mock_client = AsyncMock()
    mock_client.get = mock_get
    return mock_client
```

**Step 2: Rewrite `test_collect_hottest_basic`**

```python
@pytest.mark.anyio
async def test_collect_hottest_basic():
    """Collect from hottest: list fetch + detail fetch yields comments."""
    list_story = _make_list_story()
    detail_story = _make_detail_story(
        comments=[
            _make_comment(short_id="c1", score=15),
            _make_comment(short_id="c2", score=3, depth=1),  # nested — excluded
            _make_comment(short_id="c3", score=8, depth=0),
        ]
    )
    mock_client = _build_mock_client([list_story], {"abc123": detail_story})
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 1
    post = results[0]
    assert post.source == "lobsters"
    assert post.source_id == "lobsters_abc123"
    assert post.title == "Why debugging is painful"
    assert post.score == 25
    assert post.community == "debugging,practices"
    assert post.language == "en"
    assert len(post.top_comments) == 2
    assert post.top_comments[0]["score"] == 15
```

**Step 3: Rewrite `test_collect_tag_endpoint`**

```python
@pytest.mark.anyio
async def test_collect_tag_endpoint():
    """Tag-based identifiers use /t/{tag}.json endpoint."""
    list_story = _make_list_story(short_id="def456", tags=["devops"])
    mock_client = _build_mock_client([list_story])
    collector = LobstersCollector(keyword_filter=_kf())

    call_urls = []
    original_get = mock_client.get

    async def tracking_get(url, **kwargs):
        call_urls.append(str(url))
        return await original_get(url, **kwargs)

    mock_client.get = tracking_get

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "devops", "hot_limit": 25})

    assert len(results) == 1
    assert results[0].community == "devops"
    assert any("/t/devops.json" in u for u in call_urls)
```

**Step 4: Rewrite `test_negative_keyword_filters_story`**

```python
@pytest.mark.anyio
async def test_negative_keyword_filters_story():
    """Stories matching negative keywords are excluded (no detail fetch)."""
    list_story = _make_list_story(
        title="We're hiring senior devops engineers",
        description="Job posting for...",
    )
    mock_client = _build_mock_client([list_story])
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 0
```

**Step 5: Rewrite `test_min_score_filter`**

```python
@pytest.mark.anyio
async def test_min_score_filter():
    """Stories below min_score are excluded."""
    low = _make_list_story(short_id="low1", score=1, title="Low signal")
    high = _make_list_story(short_id="hi1", score=20, title="High signal pain point")
    mock_client = _build_mock_client([low, high])
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "hottest", "hot_limit": 50, "min_score": 5,
        })

    assert len(results) == 1
    assert results[0].source_id == "lobsters_hi1"
```

**Step 6: Rewrite `test_deleted_comments_excluded`**

```python
@pytest.mark.anyio
async def test_deleted_comments_excluded():
    """Deleted and moderated comments are excluded from top_comments."""
    list_story = _make_list_story()
    detail_story = _make_detail_story(
        comments=[
            _make_comment(short_id="c1", score=10, is_deleted=True),
            _make_comment(short_id="c2", score=8, is_moderated=True),
            _make_comment(short_id="c3", score=5),
        ]
    )
    mock_client = _build_mock_client([list_story], {"abc123": detail_story})
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 1
    assert len(results[0].top_comments) == 1
    assert results[0].top_comments[0]["body"] == "This is so frustrating, I wish there was a better tool."
```

**Step 7: Rewrite `test_pagination`**

```python
@pytest.mark.anyio
async def test_pagination():
    """Multiple pages are fetched when pages config > 1."""
    page1 = [_make_list_story(short_id=f"p1_{i}") for i in range(25)]
    page2 = [_make_list_story(short_id=f"p2_{i}") for i in range(10)]
    all_stories = page1 + page2

    # Build detail map for all stories
    detail_map = {
        s["short_id"]: _make_detail_story(short_id=s["short_id"])
        for s in all_stories
    }

    call_count = 0

    async def mock_get(url, **kwargs):
        nonlocal call_count
        url_str = str(url)
        # Detail endpoint
        if "/s/" in url_str and url_str.endswith(".json"):
            short_id = url_str.split("/s/")[1].replace(".json", "")
            return _mock_resp(detail_map.get(short_id, {}))
        # List endpoint
        call_count += 1
        page = kwargs.get("params", {}).get("page", 1)
        if page == 1:
            return _mock_resp(page1)
        return _mock_resp(page2)

    mock_client = AsyncMock()
    mock_client.get = mock_get
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "hottest", "hot_limit": 100, "pages": 2,
        })

    assert len(results) == 35
    assert call_count == 2  # 2 list page fetches
```

**Step 8: Rewrite `test_http_error_returns_empty` (unchanged logic)**

```python
@pytest.mark.anyio
async def test_http_error_returns_empty():
    """HTTP errors result in empty list, not exception."""
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=Exception("Connection refused"))
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert results == []
```

**Step 9: Remove old `_make_story` helper**

Delete the old `_make_story` function (lines 16-52 of the original file). It is fully replaced by `_make_list_story` and `_make_detail_story`.

**Step 10: Run tests**

Run: `cd backend && python -m pytest tests/collectors/test_lobsters_collector.py -v`
Expected: All 7 tests PASS.

**Step 11: Commit**

```
git add backend/tests/collectors/test_lobsters_collector.py
git commit -m "test: update Lobsters tests for detail-fetching flow"
```

---

### Task 4: Add new tests for detail failure and max_age_hours

**Files:**
- Modify: `backend/tests/collectors/test_lobsters_collector.py`

**Step 1: Add test for detail fetch failure graceful degradation**

```python
@pytest.mark.anyio
async def test_detail_fetch_failure_returns_post_without_comments():
    """If detail endpoint fails, post is still returned with empty comments."""
    list_story = _make_list_story(comment_count=10)

    async def mock_get(url, **kwargs):
        url_str = str(url)
        if "/s/" in url_str and url_str.endswith(".json"):
            raise Exception("Timeout")
        return _mock_resp([list_story])

    mock_client = AsyncMock()
    mock_client.get = mock_get
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({"identifier": "hottest", "hot_limit": 50})

    assert len(results) == 1
    assert results[0].top_comments == []  # graceful degradation
    assert results[0].num_comments == 10  # preserved from list data
```

**Step 2: Add test for max_age_hours filtering**

```python
@pytest.mark.anyio
async def test_max_age_hours_filters_old_posts():
    """Posts older than max_age_hours are excluded."""
    from datetime import datetime, timedelta, timezone

    recent = datetime.now(timezone.utc) - timedelta(hours=12)
    old = datetime.now(timezone.utc) - timedelta(hours=500)

    recent_story = _make_list_story(
        short_id="new1",
        title="Recent pain point discussion",
        created_at=recent.isoformat(),
    )
    old_story = _make_list_story(
        short_id="old1",
        title="Ancient pain point discussion",
        created_at=old.isoformat(),
    )
    mock_client = _build_mock_client([recent_story, old_story])
    collector = LobstersCollector(keyword_filter=_kf())

    with patch("app.collectors.lobsters_collector.httpx.AsyncClient") as mock_cls:
        mock_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_cls.return_value.__aexit__ = AsyncMock(return_value=False)

        results = await collector.collect({
            "identifier": "ask", "hot_limit": 50, "max_age_hours": 336,
        })

    assert len(results) == 1
    assert results[0].source_id == "lobsters_new1"
```

**Step 3: Run tests**

Run: `cd backend && python -m pytest tests/collectors/test_lobsters_collector.py -v`
Expected: All 9 tests PASS.

**Step 4: Commit**

```
git add backend/tests/collectors/test_lobsters_collector.py
git commit -m "test: add detail failure and max_age_hours tests for Lobsters"
```

---

### Task 5: Update seed config for Ask source

**Files:**
- Modify: `backend/src/app/services/seed.py:130-133`

**Step 1: Update LOBSTERS_SOURCES**

Change line 132 from:
```python
{"platform": "lobsters", "name": "Lobsters Ask", "identifier": "ask", "tier": 1, "config": {"hot_limit": 50}},
```
To:
```python
{"platform": "lobsters", "name": "Lobsters Ask", "identifier": "ask", "tier": 1, "config": {"hot_limit": 50, "pages": 2, "max_age_hours": 336}},
```

**Step 2: Run seed-related tests**

Run: `cd backend && python -m pytest tests/services/test_seed.py -v`
Expected: PASS (seed tests validate structure, not specific config values).

**Step 3: Commit**

```
git add backend/src/app/services/seed.py
git commit -m "feat: add pages and max_age_hours to Lobsters Ask seed config"
```

---

### Task 6: Live smoke test

**Step 1: Run a quick live test**

```bash
cd backend && source .venv/bin/activate && python3 -c "
import asyncio
from app.collectors.lobsters_collector import LobstersCollector
from app.collectors.keyword_filter import KeywordFilter

async def test():
    kf = KeywordFilter(positive=[], negative=['hiring', 'job posting', 'salary', 'interview', 'resume', 'looking for work', 'job hunt'])
    collector = LobstersCollector(keyword_filter=kf)

    # Hottest
    hottest = await collector.collect({'identifier': 'hottest', 'hot_limit': 10, 'pages': 1})
    print(f'Hottest: {len(hottest)} posts')
    for p in hottest[:3]:
        print(f'  [{p.score}pts {len(p.top_comments)}comments] {p.title[:60]}')

    # Ask with age filter
    ask = await collector.collect({'identifier': 'ask', 'hot_limit': 50, 'pages': 2, 'max_age_hours': 336})
    print(f'Ask (14d window): {len(ask)} posts')
    for p in ask:
        print(f'  [{p.score}pts {len(p.top_comments)}comments] {p.title[:60]}')

asyncio.run(test())
"
```

Expected: Hottest posts have `top_comments > 0` for posts with discussions. Ask posts are all within 14 days.

**Step 2: Final commit**

```
git commit --allow-empty -m "chore: verify Lobsters collector optimization live"
```

Or if no additional changes needed, skip this commit.
