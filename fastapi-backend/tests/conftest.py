"""Shared pytest configuration."""

import pytest


def pytest_configure(config: pytest.Config) -> None:
    """Register custom markers."""
    config.addinivalue_line(
        "markers",
        "integration: integration tests that require external services",
    )


def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Skip integration tests unless explicitly requested."""
    if config.getoption("-m") == "integration":
        return
    skip_integration = pytest.mark.skip(reason="integration test; run with -m integration")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip_integration)
