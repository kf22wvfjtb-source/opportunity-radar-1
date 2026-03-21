"""Tests for POST /preferences/summary/generate/stream SSE endpoint."""

import json
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import get_current_active_user, get_current_user_id
from app.api.deps import get_preference_repo, get_fact_repo

TEST_USER_ID = uuid.uuid4()


def _fake_user():
    user = MagicMock()
    user.id = TEST_USER_ID
    user.language = "zh"
    user.is_active = True
    return user


def _fake_fact(fact_text: str, **kwargs):
    f = MagicMock()
    f.id = kwargs.get("id", uuid.uuid4())
    f.fact = fact_text
    f.source = kwargs.get("source", "stated")
    f.evidence_count = kwargs.get("evidence_count", 1)
    f.contradict_count = kwargs.get("contradict_count", 0)
    f.last_reinforced_at = kwargs.get("last_reinforced_at", datetime.now(timezone.utc))
    f.category = kwargs.get("category", "interest")
    return f


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def mock_fact_repo():
    repo = AsyncMock()
    repo.get_active_facts.return_value = [
        _fake_fact("喜欢 SaaS 工具开发"),
        _fake_fact("关注开发者社区"),
    ]
    repo.count_active.return_value = 2
    return repo


@pytest.fixture
def mock_preference_repo():
    repo = AsyncMock()
    pref = MagicMock()
    pref.narrative_summary = "Updated summary"
    pref.narrative_generated_at = datetime(2026, 3, 9, 10, 0, 0, tzinfo=timezone.utc)
    repo.update_narrative.return_value = pref
    return repo


@pytest.fixture
async def client(mock_fact_repo, mock_preference_repo):
    fake_user = _fake_user()
    app.dependency_overrides[get_current_active_user] = lambda: fake_user
    app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    app.dependency_overrides[get_fact_repo] = lambda: mock_fact_repo
    app.dependency_overrides[get_preference_repo] = lambda: mock_preference_repo

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", proxy=None) as ac:
        yield ac
    app.dependency_overrides.clear()


def _parse_sse(raw_text: str) -> list[dict]:
    """Parse SSE text into a list of {event_type, data} dicts."""
    events = []
    event_type = "message"
    for line in raw_text.split("\n"):
        if line.startswith("event: "):
            event_type = line[7:].strip()
        elif line.startswith("data: "):
            data = json.loads(line[6:])
            events.append({"event": event_type, "data": data})
            event_type = "message"
    return events


@pytest.mark.anyio
async def test_stream_returns_tokens_and_done(client, mock_preference_repo):
    """Verify the SSE stream yields token events then a done event."""

    # Mock the LLM to stream 3 chunks
    async def fake_stream(*args, **kwargs):
        for chunk in ["你是", "一位", "开发者"]:
            yield chunk

    with patch("app.llm.get_llm_provider") as mock_llm_factory:
        mock_llm = MagicMock()
        mock_llm.analyze_stream = fake_stream
        mock_llm_factory.return_value = mock_llm

        response = await client.post("/api/v1/preferences/summary/generate/stream")

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]

    events = _parse_sse(response.text)

    # Should have 3 token events + 1 done event
    token_events = [e for e in events if e["event"] == "message"]
    done_events = [e for e in events if e["event"] == "done"]

    assert len(token_events) == 3
    assert token_events[0]["data"]["token"] == "你是"
    assert token_events[1]["data"]["token"] == "一位"
    assert token_events[2]["data"]["token"] == "开发者"

    assert len(done_events) == 1
    assert done_events[0]["data"]["summary"] == "你是一位开发者"

    # Verify the summary was saved to DB
    mock_preference_repo.update_narrative.assert_called_once_with(
        "你是一位开发者", TEST_USER_ID
    )


@pytest.mark.anyio
async def test_stream_no_facts_returns_422(client, mock_fact_repo):
    """When user has no facts, the endpoint should return 422."""
    mock_fact_repo.get_active_facts.return_value = []

    response = await client.post("/api/v1/preferences/summary/generate/stream")

    assert response.status_code == 422
    assert "No active facts" in response.json()["detail"]


@pytest.mark.anyio
async def test_stream_error_yields_error_event(client):
    """If the LLM raises mid-stream, an error SSE event should be emitted."""

    async def failing_stream(*args, **kwargs):
        yield "开始"
        raise RuntimeError("LLM connection lost")

    with patch("app.llm.get_llm_provider") as mock_llm_factory:
        mock_llm = MagicMock()
        mock_llm.analyze_stream = failing_stream
        mock_llm_factory.return_value = mock_llm

        response = await client.post("/api/v1/preferences/summary/generate/stream")

    assert response.status_code == 200  # SSE always starts 200

    events = _parse_sse(response.text)
    error_events = [e for e in events if e["event"] == "error"]
    assert len(error_events) == 1
    assert "LLM connection lost" in error_events[0]["data"]["message"]
