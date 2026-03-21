# Stage 1 Filter Batch Optimization

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Reduce Stage 1 LLM calls from ~3000 to ~200 by batching 15 posts per call, while guaranteeing zero post loss.

**Architecture:** Replace per-post LLM calls with chunked batch calls (15 posts/chunk). New `filter_chunk()` method handles batch prompt + response parsing. Existing `filter_post()` kept as fallback for failed chunks. `filter_batch()` orchestration logic updated to use chunks with concurrency 3.

**Tech Stack:** Python asyncio, existing LLMProvider interface, existing `extract_json` utility.

---

## Task 1: Add batch prompt constant and `filter_chunk` method

**Files:**
- Modify: `backend/src/app/analyzers/stage1_filter.py`
- Test: `backend/tests/analyzers/test_stage1.py`

### Step 1: Write tests for `filter_chunk`

Add these tests to `backend/tests/analyzers/test_stage1.py`:

```python
@pytest.mark.anyio
async def test_filter_chunk_batch_classification():
    """filter_chunk sends multiple posts in one LLM call and parses batch response."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "results": [
            {"index": 0, "has_pain_point": True, "keywords": ["slow CI"], "pain_type": "pain_point"},
            {"index": 1, "has_pain_point": False, "keywords": [], "pain_type": ""},
            {"index": 2, "has_pain_point": True, "keywords": ["need tool"], "pain_type": "solution_request"},
        ]
    })

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {"source_id": "1", "source": "reddit", "community": "webdev", "title": "Slow CI", "content": "builds take forever", "top_comments": []},
        {"source_id": "2", "source": "hn", "community": "", "title": "My new app", "content": "check it out", "top_comments": []},
        {"source_id": "3", "source": "reddit", "community": "devops", "title": "Need a tool", "content": "looking for deployment tool", "top_comments": []},
    ]

    results = await rf.filter_chunk(posts)

    # One LLM call for the whole chunk
    assert mock_llm.analyze.call_count == 1
    assert len(results) == 3
    assert results[0].has_pain_point is True
    assert results[0].source_id == "1"
    assert results[0].keywords == ["slow CI"]
    assert results[1].has_pain_point is False
    assert results[2].has_pain_point is True
    assert results[2].pain_type == "solution_request"


@pytest.mark.anyio
async def test_filter_chunk_falls_back_on_json_error():
    """When batch LLM response is unparseable, fall back to single-post calls."""
    mock_llm = AsyncMock()
    # First call (batch) returns garbage, then individual calls succeed
    mock_llm.analyze.side_effect = [
        "not valid json at all",
        json.dumps({"has_pain_point": True, "keywords": ["k1"], "pain_type": "pain_point"}),
        json.dumps({"has_pain_point": False, "keywords": [], "pain_type": ""}),
    ]

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {"source_id": "1", "source": "reddit", "community": "test", "title": "Post 1", "content": "c1", "top_comments": []},
        {"source_id": "2", "source": "hn", "community": "test", "title": "Post 2", "content": "c2", "top_comments": []},
    ]

    results = await rf.filter_chunk(posts)

    # 1 batch call + 2 individual fallback calls = 3
    assert mock_llm.analyze.call_count == 3
    assert len(results) == 2
    assert results[0].has_pain_point is True
    assert results[1].has_pain_point is False


@pytest.mark.anyio
async def test_filter_chunk_retries_missing_indices():
    """When batch response is missing some indices, retry only those posts."""
    mock_llm = AsyncMock()
    # Batch returns only index 0, missing index 1
    mock_llm.analyze.side_effect = [
        json.dumps({
            "results": [
                {"index": 0, "has_pain_point": True, "keywords": ["k1"], "pain_type": "pain_point"},
            ]
        }),
        # Individual retry for missing post
        json.dumps({"has_pain_point": False, "keywords": [], "pain_type": ""}),
    ]

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {"source_id": "1", "source": "reddit", "community": "test", "title": "Post 1", "content": "c1", "top_comments": []},
        {"source_id": "2", "source": "hn", "community": "test", "title": "Post 2", "content": "c2", "top_comments": []},
    ]

    results = await rf.filter_chunk(posts)

    # 1 batch + 1 individual retry = 2
    assert mock_llm.analyze.call_count == 2
    assert len(results) == 2
    assert results[0].has_pain_point is True
    assert results[0].source_id == "1"
    assert results[1].has_pain_point is False
    assert results[1].source_id == "2"


@pytest.mark.anyio
async def test_filter_chunk_includes_comments():
    """Batch prompt includes top comments for each post."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "results": [{"index": 0, "has_pain_point": True, "keywords": ["issue"], "pain_type": "pain_point"}]
    })

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {
            "source_id": "1", "source": "reddit", "community": "webdev",
            "title": "Question", "content": "body",
            "top_comments": [
                {"author": "u1", "body": "Same issue here!", "score": 10},
                {"author": "u2", "body": "Me too", "score": 5},
            ],
        },
    ]

    await rf.filter_chunk(posts)

    prompt = mock_llm.analyze.call_args[1]["prompt"]
    assert "Same issue here!" in prompt
```

### Step 2: Run tests to verify they fail

```bash
cd backend && python -m pytest tests/analyzers/test_stage1.py -v -k "filter_chunk"
```

Expected: FAIL — `RoughFilter` has no `filter_chunk` method.

### Step 3: Add batch prompt constant and `filter_chunk` method

In `backend/src/app/analyzers/stage1_filter.py`, add after `STAGE1_PROMPT`:

```python
STAGE1_BATCH_PROMPT = """Analyze each of the following forum posts. For each one, determine whether it contains a user pain point, frustration, or unmet need that could represent a product opportunity.

{posts_text}

Respond ONLY with valid JSON (no markdown, no code blocks). Return one result per post using the post's index number:
{{"results": [
  {{"index": 0, "has_pain_point": true/false, "keywords": ["keyword1", "keyword2"], "pain_type": "pain_point|solution_request|willingness_to_pay|feature_request|workaround"}},
  ...
]}}

Rules:
- Include a result for EVERY post index (0 to {max_index})
- Keywords should capture the core problem (2-5 keywords)
- If has_pain_point is false, set pain_type to "" and keywords to []"""
```

Add `filter_chunk` method to `RoughFilter`:

```python
async def filter_chunk(self, posts: list[dict]) -> list[FilterResult]:
    """Filter a chunk of posts with a single LLM call.

    Falls back to individual filter_post calls if the batch response
    is unparseable or incomplete.
    """
    if not posts:
        return []

    # Build numbered post text
    lines = []
    for i, post in enumerate(posts):
        comments_text = ""
        if post.get("top_comments"):
            comments_text = " | Comments: " + "; ".join(
                c.get("body", "")[:100] for c in post["top_comments"][:5]
            )
        lines.append(
            f"[{i}] Platform: {post.get('source', 'unknown')} | "
            f"Community: {post.get('community', 'unknown')}\n"
            f"    Title: {post['title']}\n"
            f"    Content: {post.get('content', '')[:500]}"
            f"{comments_text}"
        )
    posts_text = "\n\n".join(lines)

    prompt = STAGE1_BATCH_PROMPT.format(
        posts_text=posts_text,
        max_index=len(posts) - 1,
    )

    try:
        response = await self.llm.analyze(
            prompt=prompt,
            model="fast",
            system_prompt=STAGE1_SYSTEM_PROMPT,
        )
        data = extract_json(response)
        results_list = data.get("results", [])

        # Index results by their index field
        indexed: dict[int, dict] = {}
        for item in results_list:
            idx = item.get("index")
            if isinstance(idx, int) and 0 <= idx < len(posts):
                indexed[idx] = item

        # Build results, retry missing indices individually
        results: list[FilterResult] = []
        for i, post in enumerate(posts):
            if i in indexed:
                item = indexed[i]
                results.append(FilterResult(
                    has_pain_point=item.get("has_pain_point", False),
                    keywords=item.get("keywords", []),
                    pain_type=item.get("pain_type", ""),
                    source_id=post["source_id"],
                ))
            else:
                logger.warning(f"Batch missing index {i}, retrying individually: {post.get('title', '?')}")
                result = await self._filter_single(post)
                results.append(result)

        return results

    except (json.JSONDecodeError, KeyError, Exception) as e:
        logger.warning(f"Batch filter failed ({e}), falling back to individual calls for {len(posts)} posts")
        results = []
        for post in posts:
            result = await self._filter_single(post)
            results.append(result)
        return results

async def _filter_single(self, post: dict) -> FilterResult:
    """Filter a single post (used as fallback). Wraps filter_post with post dict."""
    comments_text = ""
    if post.get("top_comments"):
        comments_text = "\n".join(
            f"- {c.get('body', '')}" for c in post["top_comments"][:5]
        )
    return await self.filter_post(
        source_id=post["source_id"],
        title=post["title"],
        content=post.get("content", ""),
        comments=comments_text,
        platform=post.get("source", ""),
        community=post.get("community", ""),
    )
```

### Step 4: Run tests to verify they pass

```bash
cd backend && python -m pytest tests/analyzers/test_stage1.py -v -k "filter_chunk"
```

Expected: All 4 new tests PASS.

### Step 5: Commit

```bash
git add backend/src/app/analyzers/stage1_filter.py backend/tests/analyzers/test_stage1.py
git commit -m "feat(stage1): add filter_chunk for batch LLM classification"
```

---

## Task 2: Update `filter_batch` to use chunked processing

**Files:**
- Modify: `backend/src/app/analyzers/stage1_filter.py`
- Modify: `backend/tests/analyzers/test_stage1.py`

### Step 1: Update existing `filter_batch` tests for chunked behavior

Replace `test_filter_batch_filters_correctly` and `test_filter_batch_includes_comments_in_analysis` in the test file to work with the batch response format:

```python
@pytest.mark.anyio
async def test_filter_batch_filters_correctly():
    mock_llm = AsyncMock()
    # One batch call returns results for all 3 posts
    mock_llm.analyze.return_value = json.dumps({
        "results": [
            {"index": 0, "has_pain_point": True, "keywords": ["frustration"], "pain_type": "pain_point"},
            {"index": 1, "has_pain_point": False, "keywords": [], "pain_type": ""},
            {"index": 2, "has_pain_point": True, "keywords": ["need tool"], "pain_type": "solution_request"},
        ]
    })

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {"source_id": "1", "source": "reddit", "community": "test", "title": "Frustrated", "content": "body1", "top_comments": []},
        {"source_id": "2", "source": "hn", "community": "test", "title": "My new app", "content": "body2", "top_comments": []},
        {"source_id": "3", "source": "reddit", "community": "test", "title": "Need a tool", "content": "body3", "top_comments": []},
    ]

    results = await rf.filter_batch(posts)
    assert len(results) == 2
    assert results[0]["source_id"] == "1"
    assert results[0]["filter_keywords"] == ["frustration"]
    assert results[1]["source_id"] == "3"


@pytest.mark.anyio
async def test_filter_batch_includes_comments_in_analysis():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "results": [{"index": 0, "has_pain_point": True, "keywords": ["issue"], "pain_type": "pain_point"}]
    })

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {
            "source_id": "1", "source": "reddit", "community": "webdev",
            "title": "Question", "content": "body",
            "top_comments": [
                {"author": "user1", "body": "I have the same issue!", "score": 10},
                {"author": "user2", "body": "Me too", "score": 5},
            ],
        },
    ]

    await rf.filter_batch(posts)
    call_args = mock_llm.analyze.call_args[1]
    assert "I have the same issue!" in call_args["prompt"]
```

Add a test for multi-chunk behavior:

```python
@pytest.mark.anyio
async def test_filter_batch_splits_into_chunks():
    """filter_batch splits large input into chunks of CHUNK_SIZE."""
    mock_llm = AsyncMock()

    # Generate 20 posts — should split into 2 chunks (CHUNK_SIZE=15)
    posts = [
        {"source_id": str(i), "source": "reddit", "community": "test",
         "title": f"Post {i}", "content": f"content {i}", "top_comments": []}
        for i in range(20)
    ]

    # Chunk 1 (15 posts): all pass
    chunk1_results = [
        {"index": i, "has_pain_point": True, "keywords": [f"k{i}"], "pain_type": "pain_point"}
        for i in range(15)
    ]
    # Chunk 2 (5 posts): all fail
    chunk2_results = [
        {"index": i, "has_pain_point": False, "keywords": [], "pain_type": ""}
        for i in range(5)
    ]

    mock_llm.analyze.side_effect = [
        json.dumps({"results": chunk1_results}),
        json.dumps({"results": chunk2_results}),
    ]

    from app.analyzers.stage1_filter import CHUNK_SIZE
    rf = RoughFilter(llm=mock_llm)
    results = await rf.filter_batch(posts)

    assert mock_llm.analyze.call_count == 2  # 2 chunks
    assert len(results) == 15  # only first chunk passed
```

### Step 2: Run tests to verify they fail

```bash
cd backend && python -m pytest tests/analyzers/test_stage1.py -v -k "filter_batch"
```

Expected: FAIL — `filter_batch` still uses old per-post logic, `CHUNK_SIZE` not defined.

### Step 3: Rewrite `filter_batch`

In `backend/src/app/analyzers/stage1_filter.py`, add constant and rewrite method:

```python
CHUNK_SIZE = 15
CHUNK_CONCURRENCY = 3
```

Replace `filter_batch`:

```python
@observe(name="stage1-filter")
async def filter_batch(
    self,
    posts: list[dict],
    on_progress: Callable[[int, int], Coroutine[Any, Any, None]] | None = None,
) -> list[dict]:
    """Filter a batch of posts using chunked LLM calls.

    Posts are split into chunks of CHUNK_SIZE and processed concurrently
    (up to CHUNK_CONCURRENCY at a time). Returns only posts with pain points.
    """
    if not posts:
        return []

    total = len(posts)
    passed = 0

    # Split into chunks
    chunks = [posts[i:i + CHUNK_SIZE] for i in range(0, total, CHUNK_SIZE)]
    semaphore = asyncio.Semaphore(CHUNK_CONCURRENCY)

    async def _process_chunk(chunk: list[dict]) -> list[tuple[dict, FilterResult]]:
        async with semaphore:
            results = await self.filter_chunk(chunk)
            return list(zip(chunk, results))

    chunk_tasks = [_process_chunk(chunk) for chunk in chunks]
    chunk_results = await asyncio.gather(*chunk_tasks)

    filtered = []
    for pairs in chunk_results:
        for post, result in pairs:
            if result.has_pain_point:
                post["filter_keywords"] = result.keywords
                post["pain_type"] = result.pain_type
                filtered.append(post)
                passed += 1
        if on_progress:
            await on_progress(passed, total)

    return filtered
```

Note: removed the `concurrency` parameter since it's now controlled by `CHUNK_CONCURRENCY`.

### Step 4: Run ALL tests to verify they pass

```bash
cd backend && python -m pytest tests/analyzers/test_stage1.py -v
```

Expected: All tests PASS (old single-post tests unchanged, batch tests updated, new chunk tests pass).

### Step 5: Commit

```bash
git add backend/src/app/analyzers/stage1_filter.py backend/tests/analyzers/test_stage1.py
git commit -m "feat(stage1): rewrite filter_batch to use chunked processing"
```

---

## Task 3: Verify pipeline integration

**Files:**
- Read-only check: `backend/src/app/services/pipeline.py`

### Step 1: Check for callers passing `concurrency` parameter

```bash
cd backend && grep -rn "filter_batch" src/ tests/
```

Verify no caller passes `concurrency=` kwarg (removed in Task 2). If any do, update them.

### Step 2: Run full test suite

```bash
cd backend && python -m pytest tests/ -v
```

Expected: All tests PASS.

### Step 3: Commit (if any caller fixups were needed)

```bash
git commit -am "fix: remove deprecated concurrency param from filter_batch callers"
```
