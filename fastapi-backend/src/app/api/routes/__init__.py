"""API router aggregation."""

from fastapi import APIRouter

from app.api.routes import (
    auth,
    health,
    ingestion,
    metrics,
    query,
    retrieve,
    tenants,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(tenants.router)
api_router.include_router(users.router)
api_router.include_router(ingestion.router)
api_router.include_router(retrieve.router)
api_router.include_router(query.router)
api_router.include_router(metrics.router)
