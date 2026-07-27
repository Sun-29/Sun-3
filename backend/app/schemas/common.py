"""Unified API response schemas."""

from typing import Any, Optional

from pydantic import BaseModel


class APIResponse(BaseModel):
    """Standard success response wrapper."""

    code: int = 200
    message: str = "success"
    data: Optional[Any] = None


class APIError(BaseModel):
    """Standard error response wrapper."""

    code: int
    message: str
    detail: Optional[Any] = None


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    app_name: str
    version: str
    environment: str
