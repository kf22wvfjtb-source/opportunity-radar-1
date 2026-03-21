import pytest
import json
from unittest.mock import AsyncMock
from app.analyzers.stage1_filter import RoughFilter, FilterResult, STAGE1_SYSTEM_PROMPT

@pytest.mark.anyio
async def test_filter_post_identifies_pain_point():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "has_pain_point": True,
        "keywords": ["slow CI", "build times"]
    })

    rf = RoughFilter(llm=mock_llm)
    result = await rf.filter_post(
        source_id="t3_abc",
        title="Frustrated with slow CI builds",
        content="Every build takes 20 minutes and it's killing my productivity"
    )

    assert result.has_pain_point is True
    assert "slow CI" in result.keywords
    assert result.source_id == "t3_abc"
    mock_llm.analyze.assert_called_once()

@pytest.mark.anyio
async def test_filter_post_rejects_irrelevant():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "has_pain_point": False,
        "keywords": []
    })

    rf = RoughFilter(llm=mock_llm)
    result = await rf.filter_post(
        source_id="t3_def",
        title="Check out my new project",
        content="I built a cool app and wanted to share"
    )

    assert result.has_pain_point is False
    assert result.keywords == []

@pytest.mark.anyio
async def test_filter_post_handles_invalid_json():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = "This is not valid JSON at all"

    rf = RoughFilter(llm=mock_llm)
    result = await rf.filter_post(
        source_id="t3_ghi",
        title="Some post",
        content="Some content"
    )

    assert result.has_pain_point is False
    assert result.keywords == []

@pytest.mark.anyio
async def test_filter_post_uses_fast_tier():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"has_pain_point": False, "keywords": []})

    rf = RoughFilter(llm=mock_llm)
    await rf.filter_post(source_id="t3_x", title="test", content="test")

    call_kwargs = mock_llm.analyze.call_args[1]
    assert call_kwargs["model"] == "fast"
    assert call_kwargs["system_prompt"] == STAGE1_SYSTEM_PROMPT

@pytest.mark.anyio
async def test_filter_post_truncates_long_content():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"has_pain_point": False, "keywords": []})

    rf = RoughFilter(llm=mock_llm)
    long_content = "x" * 2000
    await rf.filter_post(source_id="t3_x", title="test", content=long_content)

    call_args = mock_llm.analyze.call_args[1]
    # The content in the prompt should be truncated
    assert len(call_args["prompt"]) < len(long_content)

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

@pytest.mark.anyio
async def test_filter_batch_empty_input():
    mock_llm = AsyncMock()
    rf = RoughFilter(llm=mock_llm)

    results = await rf.filter_batch([])
    assert results == []
    mock_llm.analyze.assert_not_called()


@pytest.mark.anyio
async def test_filter_batch_splits_into_chunks():
    """filter_batch splits large input into chunks of CHUNK_SIZE."""
    mock_llm = AsyncMock()

    from app.analyzers.stage1_filter import CHUNK_SIZE

    # Generate more posts than CHUNK_SIZE
    num_posts = CHUNK_SIZE + 5
    posts = [
        {"source_id": str(i), "source": "reddit", "community": "test",
         "title": f"Post {i}", "content": f"content {i}", "top_comments": []}
        for i in range(num_posts)
    ]

    # Chunk 1 (CHUNK_SIZE posts): all pass
    chunk1_results = [
        {"index": i, "has_pain_point": True, "keywords": [f"k{i}"], "pain_type": "pain_point"}
        for i in range(CHUNK_SIZE)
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

    rf = RoughFilter(llm=mock_llm)
    results = await rf.filter_batch(posts)

    assert mock_llm.analyze.call_count == 2  # 2 chunks
    assert len(results) == CHUNK_SIZE  # only first chunk passed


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

    assert mock_llm.analyze.call_count == 3
    assert len(results) == 2
    assert results[0].has_pain_point is True
    assert results[1].has_pain_point is False


@pytest.mark.anyio
async def test_filter_chunk_retries_missing_indices():
    """When batch response is missing some indices, retry only those posts."""
    mock_llm = AsyncMock()
    mock_llm.analyze.side_effect = [
        json.dumps({
            "results": [
                {"index": 0, "has_pain_point": True, "keywords": ["k1"], "pain_type": "pain_point"},
            ]
        }),
        json.dumps({"has_pain_point": False, "keywords": [], "pain_type": ""}),
    ]

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {"source_id": "1", "source": "reddit", "community": "test", "title": "Post 1", "content": "c1", "top_comments": []},
        {"source_id": "2", "source": "hn", "community": "test", "title": "Post 2", "content": "c2", "top_comments": []},
    ]

    results = await rf.filter_chunk(posts)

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


@pytest.mark.anyio
async def test_filter_batch_includes_opportunity_score():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "results": [
            {"index": 0, "has_pain_point": True, "keywords": ["automation"],
             "pain_type": "pain_point", "opportunity_score": 4},
            {"index": 1, "has_pain_point": False, "keywords": [],
             "pain_type": "", "opportunity_score": 0},
        ]
    })

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {"source_id": "1", "source": "reddit", "community": "webdev",
         "title": "Need automation tool", "content": "I manually do X every week",
         "top_comments": [], "score": 50, "num_comments": 10},
        {"source_id": "2", "source": "reddit", "community": "webdev",
         "title": "Fun meme", "content": "haha",
         "top_comments": [], "score": 500, "num_comments": 100},
    ]

    filtered = await rf.filter_batch(posts)
    assert len(filtered) == 1
    assert filtered[0]["opportunity_score"] == 4


@pytest.mark.anyio
async def test_filter_batch_clamps_opportunity_score():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "results": [
            {"index": 0, "has_pain_point": True, "keywords": ["test"],
             "pain_type": "pain_point", "opportunity_score": 9},
        ]
    })

    rf = RoughFilter(llm=mock_llm)
    posts = [
        {"source_id": "1", "source": "hn", "community": "",
         "title": "Test", "content": "Test content",
         "top_comments": [], "score": 0, "num_comments": 0},
    ]

    filtered = await rf.filter_batch(posts)
    assert filtered[0]["opportunity_score"] == 5
