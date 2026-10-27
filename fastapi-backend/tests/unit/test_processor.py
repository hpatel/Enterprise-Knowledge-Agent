"""Unit tests for the DocumentProcessor HTML extraction."""

import pytest

from app.ingestion.connectors.base import ConnectorDocument
from app.ingestion.processor import DocumentProcessor


@pytest.mark.asyncio
async def test_extract_html_strips_tags() -> None:
    """HTML should be converted to clean text without tags."""
    processor = DocumentProcessor()
    html = (
        b"<html><body>"
        b"<h1>Refund Policy</h1>"
        b"<p>Customers may request a refund within <strong>30 days</strong> "
        b"of purchase.</p>"
        b"<ul><li>Refunds processed in 5 business days</li></ul>"
        b"</body></html>"
    )

    text = await processor._extract_html(html)

    assert "<h1>" not in text
    assert "<strong>" not in text
    assert "Refund Policy" in text
    assert "30 days" in text
    assert "Refunds processed in 5 business days" in text


@pytest.mark.asyncio
async def test_extract_html_skips_scripts() -> None:
    """Script/style content should be excluded from extracted text."""
    processor = DocumentProcessor()
    html = (
        b"<html><body>"
        b"<p>Visible content</p>"
        b"<script>var secret = 'hidden';</script>"
        b"<style>.css { color: red; }</style>"
        b"<p>More visible content</p>"
        b"</body></html>"
    )

    text = await processor._extract_html(html)

    assert "Visible content" in text
    assert "More visible content" in text
    assert "hidden" not in text
    assert "color: red" not in text


@pytest.mark.asyncio
async def test_process_confluence_html_document() -> None:
    """A Confluence storage-format doc should process into clean text."""
    processor = DocumentProcessor()
    doc = ConnectorDocument(
        source_uri="12345",
        title="Engineering Onboarding",
        content=(
            b"<ac:structured-macro>"
            b"<h2>Section 1: Setup</h2>"
            b"<p>Install the VPN client and configure 2FA.</p>"
            b"</ac:structured-macro>"
        ),
        mime_type="text/html",
        source_type="confluence",
    )

    processed = await processor.process(doc)

    assert "Install the VPN client" in processed.text
    assert "<h2>" not in processed.text
    assert processed.source_type == "confluence"
