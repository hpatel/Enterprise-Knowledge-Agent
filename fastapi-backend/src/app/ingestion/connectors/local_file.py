"""Local filesystem connector: reads PDF/DOCX/TXT files from a directory."""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.ingestion.connectors.base import BaseConnector, ConnectorDocument

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".json"}


class LocalFileConnector(BaseConnector):
    """Connector that reads documents from a local directory."""

    connector_type = "local_file"

    def __init__(self, config: dict):
        super().__init__(config)
        self.base_path = Path(self._get_config("base_path", "/data/documents"))
        self.recursive = bool(self._get_config("recursive", True))

    def _resolve_path(self, source_uri: str) -> Path:
        """Resolve a source URI to a local path, preventing path traversal."""
        path = Path(source_uri)
        if not path.is_absolute():
            path = self.base_path / path
        path = path.resolve()
        # Ensure the resolved path is within base_path
        if not str(path).startswith(str(self.base_path.resolve())):
            raise ValueError(f"Path outside base directory: {source_uri}")
        return path

    async def list_documents(self) -> list[dict[str, Any]]:
        """List all supported documents under the base path."""
        documents = []
        base = self.base_path.resolve()
        if not base.exists():
            return documents

        pattern = "**/*" if self.recursive else "*"
        for file_path in base.glob(pattern):
            if not file_path.is_file():
                continue
            if file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue

            stat = file_path.stat()
            documents.append(
                {
                    "source_uri": str(file_path),
                    "title": file_path.stem,
                    "mime_type": _guess_mime_type(file_path.suffix),
                    "file_size": stat.st_size,
                    "modified_date": datetime.fromtimestamp(
                        stat.st_mtime, tz=timezone.utc
                    ),
                    "metadata": {
                        "extension": file_path.suffix.lower(),
                        "path": str(file_path),
                    },
                }
            )
        return documents

    async def fetch_document(self, source_uri: str) -> ConnectorDocument:
        """Fetch a document's content from the local filesystem."""
        path = self._resolve_path(source_uri)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Document not found: {source_uri}")

        content = await asyncio.to_thread(path.read_bytes)
        stat = path.stat()

        return ConnectorDocument(
            source_uri=str(path),
            title=path.stem,
            content=content,
            mime_type=_guess_mime_type(path.suffix),
            source_type="file",
            modified_date=datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
            metadata={
                "extension": path.suffix.lower(),
                "path": str(path),
                "file_size": stat.st_size,
            },
        )


def _guess_mime_type(extension: str) -> str:
    """Guess MIME type from file extension."""
    mime_map = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".txt": "text/plain",
        ".md": "text/markdown",
        ".csv": "text/csv",
        ".json": "application/json",
    }
    return mime_map.get(extension.lower(), "application/octet-stream")