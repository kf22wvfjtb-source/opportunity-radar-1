import pytest
import json
from unittest.mock import AsyncMock
from app.analyzers.stage3_evidence import EvidenceExtractor, evidence_from_single_post, _empty_evidence
from app.analyzers.stage2_cluster import OpportunityCluster

MOCK_EVIDENCE = {
    "pain_points": [{"description": "Slow deploys", "severity": "painful", "affected_users": "devops", "source_posts": [0]}],
    "user_quotes": [{"quote": "I spend 30 min waiting", "post_index": 0, "speaker_context": "devops engineer"}],
    "mentioned_tools": [{"name": "Jenkins", "sentiment": "negative", "mentioned_in": [0], "what_users_say": "Too slow"}],
    "workarounds": ["Manual scripts"],
    "pay_signals": [],
    "target_user_hints": ["DevOps engineers"],
    "solution_requests": ["Faster CI tool"],
    "urls_shared": [],
    "scale_indicators": [],
    "use_cases": ["CI/CD pipeline for microservices"],
}

def _make_cluster(title="Test", posts=None):
    return OpportunityCluster(
        title=title,
        summary="Test summary",
        post_indices=[0],
        posts=posts or [{"title": "Slow CI", "content": "I spend 30 min waiting for deploys", "source": "reddit", "community": "r/devops", "source_id": "r1", "score": 50, "num_comments": 10, "url": "https://reddit.com/r1"}],
    )

@pytest.mark.anyio
async def test_extract_single_cluster():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_EVIDENCE)
    extractor = EvidenceExtractor(llm=llm)
    result = await extractor.extract(_make_cluster())
    assert len(result["pain_points"]) == 1
    assert result["pain_points"][0]["severity"] == "painful"
    assert len(result["user_quotes"]) == 1
    # Verify fast model used
    assert llm.analyze.call_args[1].get("model") == "fast" or llm.analyze.call_args[0][1] == "fast"

@pytest.mark.anyio
async def test_extract_all_concurrent():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_EVIDENCE)
    extractor = EvidenceExtractor(llm=llm)
    clusters = [_make_cluster(f"Cluster {i}") for i in range(3)]
    results = await extractor.extract_all(clusters)
    assert len(results) == 3
    assert llm.analyze.call_count == 3

@pytest.mark.anyio
async def test_extract_fallback_on_error():
    llm = AsyncMock()
    llm.analyze.side_effect = Exception("LLM error")
    extractor = EvidenceExtractor(llm=llm)
    result = await extractor.extract(_make_cluster())
    assert result["pain_points"] == []
    assert result["user_quotes"] == []

@pytest.mark.anyio
async def test_format_posts_limits():
    """Verify content is truncated to 1500 chars, comments to 500, max 8 comments."""
    extractor = EvidenceExtractor(llm=AsyncMock())
    long_content = "x" * 3000
    post = {
        "title": "Test", "content": long_content, "source": "reddit",
        "community": "r/test", "source_id": "r1", "score": 10,
        "num_comments": 5, "url": "https://example.com",
        "top_comments": [{"body": "y" * 1000, "score": 5, "author": "user"} for _ in range(12)],
    }
    cluster = OpportunityCluster(title="Test", summary="Test", post_indices=[0], posts=[post])
    formatted = extractor._format_posts(cluster)
    # Content should be truncated
    assert "x" * 1500 in formatted
    assert "x" * 1501 not in formatted
    # Comments: only 8 should appear
    assert formatted.count("upvotes]") == 8

@pytest.mark.anyio
async def test_extract_all_progress_callback():
    llm = AsyncMock()
    llm.analyze.return_value = json.dumps(MOCK_EVIDENCE)
    extractor = EvidenceExtractor(llm=llm)
    progress_calls = []
    async def on_progress(done, total):
        progress_calls.append((done, total))
    clusters = [_make_cluster(f"C{i}") for i in range(3)]
    await extractor.extract_all(clusters, on_progress=on_progress)
    assert len(progress_calls) == 3
    assert progress_calls[-1] == (3, 3)


def test_evidence_from_single_post_basic():
    post = {
        "title": "Need tool for X",
        "content": "I manually do X every week and it takes hours",
        "url": "https://reddit.com/r/test/123",
        "source": "reddit",
        "pain_type": "pain_point",
    }
    result = evidence_from_single_post(post)

    assert len(result["pain_points"]) == 1
    assert result["pain_points"][0]["description"] == "Need tool for X"
    assert len(result["user_quotes"]) == 1
    assert "manually do X" in result["user_quotes"][0]["quote"]
    assert len(result["urls_shared"]) == 1
    assert set(result.keys()) == set(_empty_evidence().keys())


def test_evidence_from_single_post_pay_signal():
    post = {
        "title": "Budget $5k for automation tool",
        "content": "Looking for someone to build...",
        "url": "",
        "source": "freelancer",
        "pain_type": "willingness_to_pay",
    }
    result = evidence_from_single_post(post)
    assert len(result["pay_signals"]) == 1


def test_evidence_from_single_post_empty():
    post = {"title": "", "content": "", "url": "", "source": "", "pain_type": ""}
    result = evidence_from_single_post(post)
    assert set(result.keys()) == set(_empty_evidence().keys())
    assert result["pain_points"] == []
