"""Document processing: text extraction and metadata extraction.

Supports PDF (pdfplumber), DOCX (python-docx), and plain text formats.
"""

import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.ingestion.connectors.base import ConnectorDocument


@dataclass
class ProcessedDocument:
    """Result of document processing."""

    title: str
    source_uri: str
    source_type: str
    mime_type: str
    text: str
    content_hash: str
    author: str | None = None
    created_date: datetime | None = None
    modified_date: datetime | None = None
    effective_date: datetime | None = None
    expiration_date: datetime | None = None
    doc_type: str = "general"
    department: str | None = None
    version: str | None = None
    authority: str = "standard"
    metadata: dict[str, Any] = field(default_factory=dict)


class DocumentProcessor:
    """Extract text and metadata from raw document content."""

    async def process(self, doc: ConnectorDocument) -> ProcessedDocument:
        """Process a raw connector document into extractable text."""
        text = await self._extract_text(doc.content, doc.mime_type)
        metadata = self._extract_metadata(text, doc)

        content_hash = hashlib.sha256(doc.content).hexdigest()

        return ProcessedDocument(
            title=doc.title,
            source_uri=doc.source_uri,
            source_type=doc.source_type,
            mime_type=doc.mime_type,
            text=text,
            content_hash=content_hash,
            author=metadata.get("author") or doc.author,
            created_date=metadata.get("created_date") or doc.created_date,
            modified_date=metadata.get("modified_date") or doc.modified_date,
            effective_date=metadata.get("effective_date"),
            expiration_date=metadata.get("expiration_date"),
            doc_type=metadata.get("doc_type", "general"),
            department=metadata.get("department"),
            version=metadata.get("version"),
            authority=metadata.get("authority", "standard"),
            metadata=metadata,
        )

    async def _extract_text(self, content: bytes, mime_type: str) -> str:
        """Extract plain text from document content based on MIME type."""
        if mime_type == "application/pdf":
            return await self._extract_pdf(content)
        if (
            mime_type
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ):
            return await self._extract_docx(content)
        if mime_type == "text/html":
            return await self._extract_html(content)
        if mime_type in ("text/plain", "text/markdown", "text/csv"):
            return content.decode("utf-8", errors="replace")
        if mime_type == "application/json":
            return content.decode("utf-8", errors="replace")
        # Fallback: try to decode as text
        return content.decode("utf-8", errors="replace")

    async def _extract_html(self, content: bytes) -> str:
        """Extract readable text from HTML (e.g. Confluence storage format)."""
        from html.parser import HTMLParser

        class _TextExtractor(HTMLParser):
            """Minimal HTML parser that keeps block-level text separated."""

            BLOCK_TAGS = {
                "p", "div", "h1", "h2", "h3", "h4", "h5", "h6",
                "li", "tr", "td", "th", "section", "article", "pre",
                "blockquote", "br", "hr", "table", "ul", "ol",
            }

            def __init__(self) -> None:
                super().__init__(convert_charrefs=True)
                self.parts: list[str] = []
                self._skip_depth = 0  # depth inside <script>/<style>

            def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
                if tag in ("script", "style"):
                    self._skip_depth += 1
                if tag in self.BLOCK_TAGS and self._skip_depth == 0:
                    self.parts.append("\n")

            def handle_endtag(self, tag: str) -> None:
                if tag in ("script", "style") and self._skip_depth > 0:
                    self._skip_depth -= 1
                if tag in self.BLOCK_TAGS and self._skip_depth == 0:
                    self.parts.append("\n")

            def handle_data(self, data: str) -> None:
                if self._skip_depth == 0 and data.strip():
                    self.parts.append(data)

        def _extract() -> str:
            parser = _TextExtractor()
            parser.feed(content.decode("utf-8", errors="replace"))
            parser.close()
            # Collapse blank lines and strip each line
            lines = [ln.strip() for ln in "".join(parser.parts).split("\n")]
            text = "\n".join(ln for ln in lines if ln)
            return text

        import asyncio

        return await asyncio.to_thread(_extract)

    async def _extract_pdf(self, content: bytes) -> str:
        """Extract text from a PDF using pdfplumber."""
        import pdfplumber

        def _extract() -> str:
            pages = []
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                for page in pdf.pages:
                    text = page.extract_text() or ""
                    pages.append(text)
            return "\n\n".join(pages)

        import asyncio

        return await asyncio.to_thread(_extract)

    async def _extract_docx(self, content: bytes) -> str:
        """Extract text from a DOCX using python-docx."""
        import docx

        def _extract() -> str:
            document = docx.Document(io.BytesIO(content))
            paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
            return "\n\n".join(paragraphs)

        import asyncio

        return await asyncio.to_thread(_extract)

    def _extract_metadata(self, text: str, doc: ConnectorDocument) -> dict[str, Any]:
        """Extract metadata from document text and properties."""
        metadata: dict[str, Any] = {}

        # Look for common metadata patterns in the first 2000 chars
        head = text[:2000]

        # Author: "Author: X" or "By X"
        author_match = re.search(r"(?:Author|AUTHOR|author)\s*[:：]\s*(.+)", head)
        if author_match:
            metadata["author"] = author_match.group(1).strip()

        # Version: "Version: 1.2" or "v1.2"
        version_match = re.search(r"(?:Version|VERSION|version)\s*[:：]\s*([\w.\-]+)", head)
        if version_match:
            metadata["version"] = version_match.group(1).strip()

        # Doc type: "Document Type: Policy"
        doc_type_match = re.search(
            r"(?:Document Type|Doc Type|DOC TYPE)\s*[:：]\s*([\w\s\-]+)", head
        )
        if doc_type_match:
            metadata["doc_type"] = doc_type_match.group(1).strip().lower()

        # Department: "Department: HR"
        dept_match = re.search(r"(?:Department|DEPT)\s*[:：]\s*([\w\s\-]+)", head)
        if dept_match:
            metadata["department"] = dept_match.group(1).strip()

        # Effective date: "Effective Date: 2024-01-01"
        effective_match = re.search(
            r"(?:Effective Date|effective date)\s*[:：]\s*([\d\-/]+)", head
        )
        if effective_match:
            metadata["effective_date"] = _parse_date(effective_match.group(1))

        # Expiration date
        expiration_match = re.search(
            r"(?:Expiration Date|expiration date|Expiry)\s*[:：]\s*([\d\-/]+)", head
        )
        if expiration_match:
            metadata["expiration_date"] = _parse_date(expiration_match.group(1))

        # Authority level
        authority_match = re.search(
            r"(?:Authority|authority)\s*[:：]\s*(policy|sop|standard|guideline|informational)",
            head,
            re.IGNORECASE,
        )
        if authority_match:
            metadata["authority"] = authority_match.group(1).lower()

        # Merge in connector-provided metadata
        metadata.update(doc.metadata)

        return metadata


def _parse_date(value: str) -> datetime | None:
    """Parse a date string in common formats."""
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
    return None
