import uuid

import pytest

from tests.api.conftest import _make_source


@pytest.mark.anyio
async def test_list_sources_empty(client, mock_source_repo):
    mock_source_repo.list_all.return_value = []
    response = await client.get("/api/v1/sources")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.anyio
async def test_list_sources_with_results(client, mock_source_repo):
    source = _make_source()
    mock_source_repo.list_all.return_value = [source]

    response = await client.get("/api/v1/sources")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["platform"] == "reddit"
    assert data[0]["name"] == "r/SaaS"
    assert data[0]["identifier"] == "SaaS"
    assert data[0]["tier"] == 1
    assert data[0]["is_active"] is True


@pytest.mark.anyio
async def test_create_source(client, mock_source_repo):
    source = _make_source(name="r/entrepreneur", identifier="entrepreneur")
    mock_source_repo.create.return_value = source

    response = await client.post(
        "/api/v1/sources",
        json={
            "platform": "reddit",
            "name": "r/entrepreneur",
            "identifier": "entrepreneur",
            "tier": 2,
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["id"] == str(source.id)
    assert data["name"] == "r/entrepreneur"


@pytest.mark.anyio
async def test_delete_source_success(client, mock_source_repo):
    mock_source_repo.delete.return_value = True
    source_id = uuid.uuid4()

    response = await client.delete(f"/api/v1/sources/{source_id}")
    assert response.status_code == 200
    assert response.json() == {"status": "deleted"}


@pytest.mark.anyio
async def test_delete_source_not_found(client, mock_source_repo):
    mock_source_repo.delete.return_value = False
    source_id = uuid.uuid4()

    response = await client.delete(f"/api/v1/sources/{source_id}")
    assert response.status_code == 404


# --- PATCH /sources/{source_id} tests ---


@pytest.mark.anyio
async def test_update_source_toggle_active(client, mock_source_repo):
    """Toggle is_active to False."""
    source = _make_source(is_active=False)
    mock_source_repo.update.return_value = source

    source_id = source.id
    response = await client.patch(
        f"/api/v1/sources/{source_id}",
        json={"is_active": False},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(source.id)
    assert data["is_active"] is False
    assert data["platform"] == "reddit"
    assert data["name"] == "r/SaaS"
    assert data["identifier"] == "SaaS"
    assert data["tier"] == 1

    # Verify repo.update was called with correct kwargs
    mock_source_repo.update.assert_called_once()
    call_args = mock_source_repo.update.call_args
    assert call_args[1] == {"is_active": False}


@pytest.mark.anyio
async def test_update_source_rename(client, mock_source_repo):
    """Update source name only."""
    source = _make_source(name="New Name")
    mock_source_repo.update.return_value = source

    source_id = source.id
    response = await client.patch(
        f"/api/v1/sources/{source_id}",
        json={"name": "New Name"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "New Name"

    mock_source_repo.update.assert_called_once()
    call_args = mock_source_repo.update.call_args
    assert call_args[1] == {"name": "New Name"}


@pytest.mark.anyio
async def test_update_source_both_fields(client, mock_source_repo):
    """Update both is_active and name at once."""
    source = _make_source(name="Renamed", is_active=False)
    mock_source_repo.update.return_value = source

    source_id = source.id
    response = await client.patch(
        f"/api/v1/sources/{source_id}",
        json={"is_active": False, "name": "Renamed"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Renamed"
    assert data["is_active"] is False

    mock_source_repo.update.assert_called_once()
    call_args = mock_source_repo.update.call_args
    assert call_args[1] == {"is_active": False, "name": "Renamed"}


@pytest.mark.anyio
async def test_update_source_empty_body(client, mock_source_repo):
    """Empty body (no fields to update) returns 400."""
    source_id = uuid.uuid4()
    response = await client.patch(
        f"/api/v1/sources/{source_id}",
        json={},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "No fields to update"
    mock_source_repo.update.assert_not_called()


@pytest.mark.anyio
async def test_update_source_not_found(client, mock_source_repo):
    """Source not found (or doesn't belong to user) returns 404."""
    mock_source_repo.update.return_value = None
    source_id = uuid.uuid4()

    response = await client.patch(
        f"/api/v1/sources/{source_id}",
        json={"is_active": True},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Source not found"
