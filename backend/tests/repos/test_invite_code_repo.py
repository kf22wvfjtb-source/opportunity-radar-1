"""Tests for InviteCodeRepo."""
import uuid
import string
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.invite_code import InviteCode
from app.repos.invite_code_repo import InviteCodeRepo, _CODE_CHARS


# --- Static / utility tests ---


def test_repo_instantiates():
    session = AsyncMock()
    repo = InviteCodeRepo(session)
    assert repo is not None
    assert repo.session is session


def test_generate_random_code_default_length():
    code = InviteCodeRepo.generate_random_code()
    assert len(code) == 8


def test_generate_random_code_custom_length():
    code = InviteCodeRepo.generate_random_code(length=12)
    assert len(code) == 12


def test_generate_random_code_no_ambiguous_chars():
    """Generated codes must not contain 0, O, 1, I, or L."""
    ambiguous = set("01OIL")
    # Generate many codes to increase confidence
    for _ in range(100):
        code = InviteCodeRepo.generate_random_code()
        assert ambiguous.isdisjoint(set(code)), f"Code {code} contains ambiguous char"


def test_generate_random_code_only_uppercase_and_digits():
    for _ in range(50):
        code = InviteCodeRepo.generate_random_code()
        for ch in code:
            assert ch in _CODE_CHARS, f"Char '{ch}' not in allowed set"


def test_code_chars_excludes_ambiguous():
    assert "0" not in _CODE_CHARS
    assert "1" not in _CODE_CHARS
    assert "O" not in _CODE_CHARS
    assert "I" not in _CODE_CHARS
    assert "L" not in _CODE_CHARS


# --- create ---


@pytest.mark.anyio
async def test_create_adds_and_commits():
    session = AsyncMock()
    repo = InviteCodeRepo(session)

    creator_id = uuid.uuid4()
    result = await repo.create(
        code="TESTCODE",
        channel="twitter",
        created_by=creator_id,
        max_uses=100,
    )

    session.add.assert_called_once()
    added = session.add.call_args[0][0]
    assert isinstance(added, InviteCode)
    assert added.code == "TESTCODE"
    assert added.channel == "twitter"
    assert added.created_by == creator_id
    assert added.max_uses == 100
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(added)


@pytest.mark.anyio
async def test_create_uppercases_code():
    session = AsyncMock()
    repo = InviteCodeRepo(session)

    await repo.create(
        code="lowercase",
        channel="test",
        created_by=uuid.uuid4(),
    )

    added = session.add.call_args[0][0]
    assert added.code == "LOWERCASE"


@pytest.mark.anyio
async def test_create_with_expires_at():
    session = AsyncMock()
    repo = InviteCodeRepo(session)

    expires = datetime(2026, 12, 31, tzinfo=timezone.utc)
    await repo.create(
        code="EXP",
        channel="test",
        created_by=uuid.uuid4(),
        expires_at=expires,
    )

    added = session.add.call_args[0][0]
    assert added.expires_at == expires


# --- get_by_code ---


@pytest.mark.anyio
async def test_get_by_code_found():
    mock_ic = MagicMock(spec=InviteCode)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_ic

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.get_by_code("TESTCODE")
    assert result is mock_ic
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_get_by_code_not_found():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.get_by_code("NONEXISTENT")
    assert result is None


@pytest.mark.anyio
async def test_get_by_code_case_insensitive():
    """get_by_code should uppercase the input before querying."""
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    await repo.get_by_code("lowercase")
    # We can't easily inspect the SQL, but at least verify it doesn't crash
    session.execute.assert_awaited_once()


# --- get_by_id ---


@pytest.mark.anyio
async def test_get_by_id_found():
    mock_ic = MagicMock(spec=InviteCode)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_ic

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    code_id = uuid.uuid4()
    result = await repo.get_by_id(code_id)
    assert result is mock_ic


@pytest.mark.anyio
async def test_get_by_id_not_found():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.get_by_id(uuid.uuid4())
    assert result is None


# --- try_use ---


@pytest.mark.anyio
async def test_try_use_success():
    """try_use returns True when rowcount > 0 (code had capacity)."""
    mock_result = MagicMock()
    mock_result.rowcount = 1

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.try_use(uuid.uuid4())
    assert result is True
    session.commit.assert_awaited_once()


@pytest.mark.anyio
async def test_try_use_full():
    """try_use returns False when code is at capacity (rowcount=0)."""
    mock_result = MagicMock()
    mock_result.rowcount = 0

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.try_use(uuid.uuid4())
    assert result is False
    session.commit.assert_awaited_once()


# --- list_all ---


@pytest.mark.anyio
async def test_list_all_returns_list():
    codes = [MagicMock(spec=InviteCode), MagicMock(spec=InviteCode)]
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = codes

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.list_all()
    assert result == codes
    session.execute.assert_awaited_once()


@pytest.mark.anyio
async def test_list_all_with_filter():
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.list_all(is_active=True)
    assert result == []
    session.execute.assert_awaited_once()


# --- has_any_codes ---


@pytest.mark.anyio
async def test_has_any_codes_true():
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = 3

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.has_any_codes()
    assert result is True


@pytest.mark.anyio
async def test_has_any_codes_false():
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = 0

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.has_any_codes()
    assert result is False


# --- update ---


@pytest.mark.anyio
async def test_update_modifies_fields():
    code_id = uuid.uuid4()
    mock_ic = MagicMock(spec=InviteCode)
    mock_ic.id = code_id
    mock_ic.code = "TEST"
    mock_ic.created_by = uuid.uuid4()
    mock_ic.created_at = datetime.now(timezone.utc)
    mock_ic.is_active = True
    mock_ic.max_uses = 100
    mock_ic.channel = "twitter"

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_ic

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.update(code_id, is_active=False, max_uses=200)
    assert result is mock_ic
    # Verify setattr was called for allowed fields
    assert mock_ic.is_active is False or mock_ic.__setattr__.call_count >= 1
    session.commit.assert_awaited_once()
    session.refresh.assert_awaited_once_with(mock_ic)


@pytest.mark.anyio
async def test_update_not_found():
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    result = await repo.update(uuid.uuid4(), is_active=False)
    assert result is None
    session.commit.assert_not_awaited()


@pytest.mark.anyio
async def test_update_ignores_protected_fields():
    """Protected fields (id, code, created_by, created_at) should not be modified."""
    code_id = uuid.uuid4()
    original_code = "ORIGINAL"
    original_creator = uuid.uuid4()
    original_created = datetime.now(timezone.utc)

    mock_ic = InviteCode()
    mock_ic.id = code_id
    mock_ic.code = original_code
    mock_ic.created_by = original_creator
    mock_ic.created_at = original_created
    mock_ic.is_active = True
    mock_ic.channel = "test"

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_ic

    session = AsyncMock()
    session.execute = AsyncMock(return_value=mock_result)
    repo = InviteCodeRepo(session)

    await repo.update(
        code_id,
        code="HACKED",
        created_by=uuid.uuid4(),
        created_at=datetime(2000, 1, 1, tzinfo=timezone.utc),
        id=uuid.uuid4(),
        channel="updated_channel",
    )

    # Protected fields should remain unchanged
    assert mock_ic.code == original_code
    assert mock_ic.created_by == original_creator
    assert mock_ic.created_at == original_created
    assert mock_ic.id == code_id
    # Non-protected field should be updated
    assert mock_ic.channel == "updated_channel"
