import hashlib
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.opportunity_embedding import OpportunityEmbedding
from app.repos.opportunity_embedding_repo import OpportunityEmbeddingRepo


# ── Static method tests (pure logic, no DB) ──────────────────────────


def test_build_source_text_all_fields():
    """build_source_text with all fields present concatenates them with newlines."""
    opp = MagicMock()
    opp.title = "AI Code Review Tool"
    opp.one_liner = "Automated PR reviews using LLMs"
    opp.pain_description = "Developers spend too much time on code reviews"
    opp.category = "developer_tools"

    result = OpportunityEmbeddingRepo.build_source_text(opp)

    assert result == (
        "AI Code Review Tool\n"
        "Automated PR reviews using LLMs\n"
        "Developers spend too much time on code reviews\n"
        "developer_tools"
    )


def test_build_source_text_missing_fields():
    """build_source_text handles None fields gracefully by skipping them."""
    opp = MagicMock()
    opp.title = "AI Code Review Tool"
    opp.one_liner = None
    opp.pain_description = None
    opp.category = "developer_tools"

    result = OpportunityEmbeddingRepo.build_source_text(opp)

    assert result == "AI Code Review Tool\ndeveloper_tools"
    # Ensure no extra newlines from None fields
    assert "\n\n" not in result


def test_build_source_text_all_none():
    """build_source_text handles all None fields (except title which is required)."""
    opp = MagicMock()
    opp.title = "Some Title"
    opp.one_liner = None
    opp.pain_description = None
    opp.category = None

    result = OpportunityEmbeddingRepo.build_source_text(opp)

    assert result == "Some Title"


def test_compute_hash_deterministic():
    """compute_hash returns the same SHA-256 hex digest for the same input."""
    text = "AI Code Review Tool\nAutomated PR reviews"
    expected = hashlib.sha256(text.encode("utf-8")).hexdigest()

    result = OpportunityEmbeddingRepo.compute_hash(text)

    assert result == expected
    assert len(result) == 64  # SHA-256 hex digest is 64 chars


def test_compute_hash_different_inputs():
    """compute_hash returns different hashes for different inputs."""
    hash1 = OpportunityEmbeddingRepo.compute_hash("text one")
    hash2 = OpportunityEmbeddingRepo.compute_hash("text two")

    assert hash1 != hash2


# ── Repo instantiation ───────────────────────────────────────────────


def test_repo_instantiates():
    session = AsyncMock()
    repo = OpportunityEmbeddingRepo(session)
    assert repo is not None
    assert repo.session is session


def test_repo_has_required_methods():
    repo = OpportunityEmbeddingRepo(AsyncMock())
    assert hasattr(repo, "build_source_text")
    assert hasattr(repo, "compute_hash")
    assert hasattr(repo, "get_by_opportunity_id")
    assert hasattr(repo, "upsert")
    assert hasattr(repo, "get_missing_opportunity_ids")
    assert hasattr(repo, "search_similar")
    assert hasattr(repo, "delete_by_opportunity_id")


# ── DB method tests (mock session) ───────────────────────────────────


@pytest.mark.anyio
async def test_get_by_opportunity_id_found():
    mock_embedding = MagicMock(spec=OpportunityEmbedding)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_embedding

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunityEmbeddingRepo(session)

    opp_id = uuid.uuid4()
    result = await repo.get_by_opportunity_id(opp_id)

    assert result == mock_embedding
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_by_opportunity_id_not_found():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunityEmbeddingRepo(session)

    result = await repo.get_by_opportunity_id(uuid.uuid4())

    assert result is None
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_upsert_creates_new_embedding():
    """upsert should add and flush when no existing embedding."""
    import numpy as np

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunityEmbeddingRepo(session)

    opp_id = uuid.uuid4()
    embedding = np.random.rand(1024).astype(np.float32)

    result = await repo.upsert(
        opportunity_id=opp_id,
        embedding=embedding,
        model_name="text-embedding-v4",
        source_text_hash="abc123",
    )

    session.add.assert_called_once()
    session.flush.assert_awaited_once()
    assert result is not None


@pytest.mark.anyio
async def test_upsert_updates_existing_embedding():
    """upsert should update fields on existing embedding."""
    import numpy as np

    existing = MagicMock(spec=OpportunityEmbedding)
    existing.opportunity_id = uuid.uuid4()

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = existing

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunityEmbeddingRepo(session)

    embedding = np.random.rand(1024).astype(np.float32)

    result = await repo.upsert(
        opportunity_id=existing.opportunity_id,
        embedding=embedding,
        model_name="text-embedding-v4",
        source_text_hash="def456",
    )

    session.flush.assert_awaited_once()
    # Verify fields were actually updated
    assert existing.embedding == embedding.tolist()
    assert existing.model_name == "text-embedding-v4"
    assert existing.source_text_hash == "def456"
    assert result is existing


@pytest.mark.anyio
async def test_get_missing_opportunity_ids_returns_missing():
    """get_missing_opportunity_ids returns IDs that don't have embeddings."""
    id1 = uuid.uuid4()
    id2 = uuid.uuid4()
    id3 = uuid.uuid4()

    # Simulate that id2 already has an embedding
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [id2]

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunityEmbeddingRepo(session)

    result = await repo.get_missing_opportunity_ids([id1, id2, id3])

    # Should return id1 and id3 (missing)
    assert set(result) == {id1, id3}
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_missing_opportunity_ids_empty_input():
    """get_missing_opportunity_ids returns empty list for empty input."""
    session = AsyncMock()
    repo = OpportunityEmbeddingRepo(session)

    result = await repo.get_missing_opportunity_ids([])

    assert result == []
    session.execute.assert_not_awaited()


@pytest.mark.anyio
async def test_get_missing_opportunity_ids_all_present():
    """get_missing_opportunity_ids returns empty when all have embeddings."""
    id1 = uuid.uuid4()
    id2 = uuid.uuid4()

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [id1, id2]

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunityEmbeddingRepo(session)

    result = await repo.get_missing_opportunity_ids([id1, id2])

    assert result == []


@pytest.mark.anyio
async def test_search_similar_returns_results():
    """search_similar returns (opportunity_id, distance) pairs ordered by distance."""
    id1 = uuid.uuid4()
    id2 = uuid.uuid4()

    mock_result = MagicMock()
    mock_result.all.return_value = [(id1, 0.15), (id2, 0.32)]

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunityEmbeddingRepo(session)

    user_id = uuid.uuid4()
    query_embedding = [0.1] * 1024

    result = await repo.search_similar(
        query_embedding=query_embedding,
        user_id=user_id,
        limit=10,
    )

    assert result == [(id1, 0.15), (id2, 0.32)]
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_search_similar_returns_empty():
    """search_similar returns empty list when no matches."""
    mock_result = MagicMock()
    mock_result.all.return_value = []

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = OpportunityEmbeddingRepo(session)

    result = await repo.search_similar(
        query_embedding=[0.1] * 1024,
        user_id=uuid.uuid4(),
        limit=10,
    )

    assert result == []
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_delete_by_opportunity_id():
    """delete_by_opportunity_id executes delete and flushes."""
    session = AsyncMock()
    session.execute = AsyncMock()
    repo = OpportunityEmbeddingRepo(session)

    opp_id = uuid.uuid4()
    await repo.delete_by_opportunity_id(opp_id)

    session.execute.assert_awaited_once()
    session.flush.assert_awaited_once()
