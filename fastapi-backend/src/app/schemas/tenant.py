"""Tenant schemas."""

from pydantic import BaseModel, Field
from uuid import UUID


class TenantBase(BaseModel):
    """Base tenant schema."""

    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255, pattern="^[a-z0-9-]+$")


class TenantCreate(TenantBase):
    """Tenant creation schema."""

    pass


class TenantUpdate(BaseModel):
    """Tenant update schema."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    status: str | None = Field(default=None, pattern="^(active|inactive)$")


class TenantRead(TenantBase):
    """Tenant read schema."""

    id: UUID
    status: str
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True