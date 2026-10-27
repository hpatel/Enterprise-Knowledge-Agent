"""Connector registry and factory."""

from typing import Any

from app.ingestion.connectors.base import KnowledgeConnector
from app.ingestion.connectors.confluence import ConfluenceConnector
from app.ingestion.connectors.google_drive import GoogleDriveConnector
from app.ingestion.connectors.local_file import LocalFileConnector
from app.ingestion.connectors.slack import SlackConnector

# Registry of available connector types
CONNECTOR_REGISTRY: dict[str, type] = {
    "local_file": LocalFileConnector,
    "google_drive": GoogleDriveConnector,
    "confluence": ConfluenceConnector,
    "slack": SlackConnector,
}


def create_connector(connector_type: str, config: dict[str, Any]) -> KnowledgeConnector:
    """Create a connector instance from its type and config."""
    connector_class = CONNECTOR_REGISTRY.get(connector_type)
    if connector_class is None:
        raise ValueError(f"Unknown connector type: {connector_type}")
    return connector_class(config)


def get_connector_types() -> list[str]:
    """Return the list of supported connector types."""
    return list(CONNECTOR_REGISTRY.keys())