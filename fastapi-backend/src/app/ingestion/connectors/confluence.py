"""Confluence connector: lists and fetches pages from Confluence Cloud.

Uses the Confluence Cloud REST API v2 (``/api/v2``).

Authentication options:
1. Basic Auth — ``username`` (account email) + ``api_token`` (Atlassian API token).
   Recommended for personal/small-team use.
2. OAuth 2.0 M2M (client credentials) — ``client_id`` + ``client_secret`` +
   ``cloud_id``. Recommended for service accounts / production.

Config keys:
- base_url: e.g. "https://your-org.atlassian.net/wiki"
- space_key: the space key, e.g. "ENG" (resolved to space-id internally)
- username + api_token  (Basic Auth)
- OR client_id + client_secret + cloud_id  (OAuth M2M)
"""

from datetime import datetime
from typing import Any

import httpx

from app.ingestion.connectors.base import BaseConnector, ConnectorDocument

# Confluence Cloud OAuth M2M token endpoint
ATLASSIAN_TOKEN_URL = "https://auth.atlassian.com/oauth/token"  # noqa: S105 (public URL, not a secret)
PAGE_LIMIT = 100


class ConfluenceConnector(BaseConnector):
    """Connector that reads pages from Confluence Cloud (REST API v2)."""

    connector_type = "confluence"

    def __init__(self, config: dict):
        super().__init__(config)
        self.base_url = self._get_config("base_url", "").rstrip("/")
        self.space_key = self._get_config("space_key")

        # Basic Auth
        self.username = self._get_config("username")
        self.api_token = self._get_config("api_token")

        # OAuth 2.0 M2M (client credentials)
        self.client_id = self._get_config("client_id")
        self.client_secret = self._get_config("client_secret")
        self.cloud_id = self._get_config("cloud_id")

        self._auth: tuple[str, str] | None = None
        self._bearer_token: str | None = None
        self._space_id: str | None = None

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    @property
    def auth(self) -> tuple[str, str]:
        """Basic auth tuple (email, API token)."""
        if self._auth is None:
            if not self.username or not self.api_token:
                raise ValueError(
                    "Confluence connector requires 'username' and 'api_token' "
                    "(Basic Auth) or 'client_id'/'client_secret'/'cloud_id' "
                    "(OAuth M2M)."
                )
            self._auth = (self.username, self.api_token)
        return self._auth

    async def _get_bearer_token(self, client: httpx.AsyncClient) -> str:
        """Exchange client credentials for an access token (OAuth M2M)."""
        if self._bearer_token:
            return self._bearer_token

        if not self.client_id or not self.client_secret or not self.cloud_id:
            raise ValueError(
                "OAuth M2M requires 'client_id', 'client_secret', and 'cloud_id'."
            )

        response = await client.post(
            ATLASSIAN_TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "audience": "api.atlassian.com",
            },
        )
        response.raise_for_status()
        data = response.json()
        self._bearer_token = data["access_token"]
        return self._bearer_token

    def _headers(self, token: str | None = None) -> dict[str, str]:
        """Build request headers for the configured auth method."""
        if token:
            return {"Authorization": f"Bearer {token}"}
        return {}

    # ------------------------------------------------------------------
    # Space resolution (v2 uses space-id, not space-key)
    # ------------------------------------------------------------------

    async def _resolve_space_id(self, client: httpx.AsyncClient) -> str:
        """Resolve the configured space_key to a space-id (v2 API)."""
        if self._space_id:
            return self._space_id

        if not self.space_key:
            raise ValueError("space_key is required for Confluence connector")

        url = f"{self.base_url}/api/v2/spaces"
        params = {"keys": self.space_key, "limit": 1}

        response = await client.get(url, params=params, auth=self.auth)
        if response.status_code >= 400:
            raise ValueError(
                f"Failed to resolve Confluence space '{self.space_key}': "
                f"HTTP {response.status_code}: {response.text[:300]}"
            )
        data = response.json()

        results = data.get("results", [])
        if not results:
            raise ValueError(f"Confluence space '{self.space_key}' not found")

        self._space_id = str(results[0]["id"])
        return self._space_id

    # ------------------------------------------------------------------
    # Document listing
    # ------------------------------------------------------------------

    async def list_documents(self) -> list[dict[str, Any]]:
        """List pages in the configured Confluence space (v2 API)."""
        if not self.base_url:
            raise ValueError("base_url is required for Confluence connector")

        documents: list[dict[str, Any]] = []

        async with httpx.AsyncClient(timeout=30) as client:
            space_id = await self._resolve_space_id(client)

            url = f"{self.base_url}/api/v2/spaces/{space_id}/pages"
            # NOTE: no body-format here — page bodies are only returned when a
            # valid body representation is requested. Omitting it keeps the
            # listing lightweight and avoids 400s from invalid values.
            params: dict[str, Any] = {"limit": PAGE_LIMIT}

            while url:
                response = await client.get(url, params=params, auth=self.auth)
                if response.status_code >= 400:
                    raise ValueError(
                        f"Failed to list Confluence pages in space '{self.space_key}': "
                        f"HTTP {response.status_code}: {response.text[:300]}"
                    )
                data = response.json()

                for page in data.get("results", []):
                    version = page.get("version", {})
                    page_id = str(page["id"])
                    documents.append(
                        {
                            "source_uri": page_id,
                            "title": page.get("title", page_id),
                            "mime_type": "text/html",
                            "modified_date": _parse_datetime(version.get("when")),
                            "metadata": {
                                "confluence_page_id": page_id,
                                "space_key": self.space_key,
                                "space_id": space_id,
                                "version": (
                                    str(version.get("number"))
                                    if version.get("number") is not None
                                    else None
                                ),
                            },
                        }
                    )

                # v2 cursor-based pagination
                next_link = data.get("_links", {}).get("next")
                if next_link:
                    url = f"{self.base_url}{next_link}"
                    params = {}
                else:
                    url = None

        return documents

    # ------------------------------------------------------------------
    # Document fetch
    # ------------------------------------------------------------------

    async def fetch_document(self, source_uri: str) -> ConnectorDocument:
        """Fetch a Confluence page's content by page ID (v2 API)."""
        url = f"{self.base_url}/api/v2/pages/{source_uri}"
        params = {"body-format": "storage"}

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url, params=params, auth=self.auth)
            if response.status_code >= 400:
                raise ValueError(
                    f"Failed to fetch Confluence page {source_uri}: "
                    f"HTTP {response.status_code}: {response.text[:300]}"
                )
            page = response.json()

        body = page.get("body", {}).get("storage", {}).get("value", "")
        version = page.get("version", {})
        page_id = str(source_uri)

        return ConnectorDocument(
            source_uri=page_id,
            title=page.get("title", page_id),
            content=body.encode("utf-8"),
            mime_type="text/html",
            source_type="confluence",
            modified_date=_parse_datetime(version.get("when")),
            metadata={
                "confluence_page_id": page_id,
                "space_key": self.space_key,
                "version": (
                    str(version.get("number"))
                    if version.get("number") is not None
                    else None
                ),
            },
        )


def _parse_datetime(value: str | None) -> datetime | None:
    """Parse an ISO datetime string."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
