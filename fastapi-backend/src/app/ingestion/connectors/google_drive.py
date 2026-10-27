"""Google Drive connector: lists and fetches documents from Google Drive.

Supports two authentication methods:
1. Service account JSON key (``service_account_file``) — machine-to-machine.
2. OAuth 2.0 user consent (``client_id`` + ``client_secret`` + ``refresh_token``)
   — human-owned Drive, best for reading personal/shared-drive folders.

The connector auto-refreshes OAuth access tokens on each API call.
Uses the Google Drive API v3.
"""

import asyncio
from datetime import datetime
from typing import Any

from app.ingestion.connectors.base import BaseConnector, ConnectorDocument

SUPPORTED_MIME_TYPES = {
    "application/pdf",
    "application/vnd.google-apps.document",
    "text/plain",
    "text/markdown",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"  # noqa: S105 (public URL, not a secret)


class GoogleDriveConnector(BaseConnector):
    """Connector that reads documents from Google Drive."""

    connector_type = "google_drive"

    def __init__(self, config: dict):
        super().__init__(config)
        self.folder_id = self._get_config("folder_id")

        # Method 1: service account
        self.service_account_file = self._get_config("service_account_file")

        # Method 2: OAuth 2.0 user consent
        self.client_id = self._get_config("client_id")
        self.client_secret = self._get_config("client_secret")
        self.refresh_token = self._get_config("refresh_token")
        self.token_uri = self._get_config("token_uri", GOOGLE_TOKEN_ENDPOINT)

        self._service = None

    def _build_credentials(self):
        """Build Google credentials from whichever auth method is configured."""
        if self.service_account_file:
            from google.oauth2 import service_account

            return service_account.Credentials.from_service_account_file(
                self.service_account_file,
                scopes=[DRIVE_READONLY_SCOPE],
            )

        if self.client_id and self.client_secret and self.refresh_token:
            from google.oauth2.credentials import Credentials

            return Credentials(
                token=None,
                refresh_token=self.refresh_token,
                token_uri=self.token_uri,
                client_id=self.client_id,
                client_secret=self.client_secret,
                scopes=[DRIVE_READONLY_SCOPE],
            )

        raise ValueError(
            "Google Drive connector requires either 'service_account_file' or "
            "('client_id', 'client_secret', 'refresh_token') in config."
        )

    @property
    def service(self):
        """Lazy-initialize the Google Drive service."""
        if self._service is None:
            from googleapiclient.discovery import build

            credentials = self._build_credentials()
            self._service = build("drive", "v3", credentials=credentials)
        return self._service

    async def list_documents(self) -> list[dict[str, Any]]:
        """List documents in the configured Drive folder."""
        if not self.folder_id:
            raise ValueError("folder_id is required for Google Drive connector")

        def _list() -> list[dict[str, Any]]:
            results = []
            page_token = None
            while True:
                response = (
                    self.service.files()
                    .list(
                        q=f"'{self.folder_id}' in parents and trashed=false",
                        fields="nextPageToken, files(id, name, mimeType, modifiedTime, size)",
                        pageToken=page_token,
                    )
                    .execute()
                )
                for file in response.get("files", []):
                    if file.get("mimeType") in SUPPORTED_MIME_TYPES:
                        results.append(
                            {
                                "source_uri": file["id"],
                                "title": file["name"],
                                "mime_type": file.get("mimeType", "application/octet-stream"),
                                "file_size": int(file.get("size", 0) or 0),
                                "modified_date": _parse_datetime(file.get("modifiedTime")),
                                "metadata": {"drive_file_id": file["id"]},
                            }
                        )
                page_token = response.get("nextPageToken")
                if not page_token:
                    break
            return results

        return await asyncio.to_thread(_list)

    async def fetch_document(self, source_uri: str) -> ConnectorDocument:
        """Fetch a document's content from Google Drive by file ID."""
        def _fetch() -> ConnectorDocument:
            file_meta = (
                self.service.files()
                .get(fileId=source_uri, fields="id, name, mimeType, modifiedTime")
                .execute()
            )
            mime_type = file_meta.get("mimeType", "application/octet-stream")

            if mime_type == "application/vnd.google-apps.document":
                # Export Google Docs as plain text
                content = (
                    self.service.files()
                    .export(fileId=source_uri, mimeType="text/plain")
                    .execute()
                )
                mime_type = "text/plain"
            else:
                content = (
                    self.service.files()
                    .get_media(fileId=source_uri)
                    .execute()
                )

            return ConnectorDocument(
                source_uri=source_uri,
                title=file_meta.get("name", source_uri),
                content=content,
                mime_type=mime_type,
                source_type="google_drive",
                modified_date=_parse_datetime(file_meta.get("modifiedTime")),
                metadata={"drive_file_id": source_uri},
            )

        return await asyncio.to_thread(_fetch)


def _parse_datetime(value: str | None) -> datetime | None:
    """Parse an RFC3339 datetime string."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
