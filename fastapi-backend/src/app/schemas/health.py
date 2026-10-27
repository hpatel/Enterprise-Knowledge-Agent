"""Pydantic schemas for the health endpoint."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Structured health check response."""

    status: str
    app_name: str
    environment: str
    version: str
