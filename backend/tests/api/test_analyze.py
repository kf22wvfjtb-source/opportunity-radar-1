from unittest.mock import patch, AsyncMock

import pytest


@pytest.mark.anyio
async def test_trigger_analysis(client):
    with patch(
        "app.services.pipeline_factory.run_pipeline_for_user", new_callable=AsyncMock
    ):
        response = await client.post("/api/v1/analyze/trigger")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "triggered"
    assert "pipeline" in data["message"].lower()
