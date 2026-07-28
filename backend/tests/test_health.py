"""Health check endpoint tests (no DB required)."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_check(async_client: AsyncClient) -> None:
    """Verify that GET /health returns healthy status."""
    response = await async_client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app_name"] == "ShoeODM"
    assert data["version"] == "0.1.0"
    assert "environment" in data
