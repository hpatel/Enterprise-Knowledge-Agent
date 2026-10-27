"""Slack connector: lists and fetches messages from Slack channels.

Uses the Slack Web API. Requires a bot token with channels:history and
channels:read scopes, plus a list of channel IDs in the connector config.
"""

import asyncio
from datetime import datetime, timezone
from typing import Any

import httpx

from app.ingestion.connectors.base import BaseConnector, ConnectorDocument


class SlackConnector(BaseConnector):
    """Connector that reads messages from Slack channels."""

    connector_type = "slack"

    def __init__(self, config: dict):
        super().__init__(config)
        self.bot_token = self._get_config("bot_token")
        self.channel_ids = self._get_config("channel_ids", [])
        self.lookback_days = int(self._get_config("lookback_days", 30))
        self.api_base = "https://slack.com/api"

    @property
    def headers(self) -> dict[str, str]:
        """Auth headers for Slack API."""
        return {"Authorization": f"Bearer {self.bot_token}"}

    async def list_documents(self) -> list[dict[str, Any]]:
        """List recent messages from configured channels."""
        if not self.bot_token or not self.channel_ids:
            raise ValueError("bot_token and channel_ids are required for Slack connector")

        documents = []
        oldest = datetime.now(timezone.utc).timestamp() - self.lookback_days * 86400

        async with httpx.AsyncClient(timeout=30) as client:
            for channel_id in self.channel_ids:
                response = await client.get(
                    f"{self.api_base}/conversations.history",
                    headers=self.headers,
                    params={"channel": channel_id, "limit": 100, "oldest": oldest},
                )
                data = response.json()
                if not data.get("ok"):
                    continue

                for message in data.get("messages", []):
                    if message.get("subtype"):
                        continue  # Skip system messages
                    text = message.get("text", "").strip()
                    if not text:
                        continue

                    ts = float(message.get("ts", 0))
                    documents.append(
                        {
                            "source_uri": f"{channel_id}:{message.get('ts', '')}",
                            "title": f"Slack #{channel_id} message",
                            "mime_type": "text/plain",
                            "modified_date": datetime.fromtimestamp(ts, tz=timezone.utc),
                            "metadata": {
                                "channel_id": channel_id,
                                "ts": message.get("ts"),
                                "user": message.get("user"),
                            },
                        }
                    )

        return documents

    async def fetch_document(self, source_uri: str) -> ConnectorDocument:
        """Fetch a Slack message by its source URI (channel_id:ts)."""
        channel_id, ts = source_uri.split(":", 1)

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{self.api_base}/conversations.history",
                headers=self.headers,
                params={"channel": channel_id, "limit": 1, "latest": ts, "inclusive": True},
            )
            data = response.json()

        if not data.get("ok") or not data.get("messages"):
            raise FileNotFoundError(f"Slack message not found: {source_uri}")

        message = data["messages"][0]
        text = message.get("text", "").strip()
        ts = float(message.get("ts", 0))

        return ConnectorDocument(
            source_uri=source_uri,
            title=f"Slack #{channel_id} message",
            content=text.encode("utf-8"),
            mime_type="text/plain",
            source_type="slack",
            modified_date=datetime.fromtimestamp(ts, tz=timezone.utc),
            metadata={
                "channel_id": channel_id,
                "ts": message.get("ts"),
                "user": message.get("user"),
            },
        )