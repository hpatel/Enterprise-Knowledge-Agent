"""Connector framework: protocol, data types, and registry.

A connector is responsible for listing and fetching documents from an
external source (local filesystem, Google Drive, Confluence, Slack).
"""

from abc import abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class ConnectorDocument:
    """A document discovered by a connector."""

    source_uri: str
    title: str
    content: bytes
    mime_type: str
    source_type: str = "file"
    author: str | None = None
    created_date: datetime | None = None
    modified_date: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class KnowledgeConnector(Protocol):
    """Protocol for knowledge connectors."""

    connector_type: str

    @abstractmethod
    async def list_documents(self) -> list[dict[str, Any]]:
        """List available documents (metadata only, no content)."""
        ...

    @abstractmethod
    async def fetch_document(self, source_uri: str) -> ConnectorDocument:
        """Fetch a document's full content by its source URI."""
        ...

    @abstractmethod
    async def watch(self) -> None:
        """Start watching for changes (optional; no-op by default)."""
        ...


class BaseConnector:
    """Base class providing common connector behavior."""

    connector_type: str = "base"

    def __init__(self, config: dict[str, Any]):
        self.config = config or {}

    async def watch(self) -> None:
        """Default no-op watch implementation."""
        return None

    def _get_config(self, key: str, default: Any = None) -> Any:
        """Get a config value with a default."""
        return self.config.get(key, default)