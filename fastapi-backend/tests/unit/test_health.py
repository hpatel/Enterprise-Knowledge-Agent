"""Unit tests for the health endpoint."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health_returns_ok() -> None:
    settings = Settings(environment="test")
    app = create_app(settings)
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app_name"] == settings.app_name
    assert body["environment"] == "test"
    assert body["version"] == "0.1.0"


def test_health_returns_structured_json() -> None:
    settings = Settings(environment="test")
    app = create_app(settings)
    client = TestClient(app)

    response = client.get("/api/v1/health")

    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body.keys()) == {"status", "app_name", "environment", "version"}
