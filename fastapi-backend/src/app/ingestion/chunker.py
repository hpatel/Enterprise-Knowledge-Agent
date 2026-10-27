"""Semantic chunking: split documents into chunks by heading/section.

Chunks preserve section paths and page numbers for retrieval context.
"""

import re
from dataclasses import dataclass, field
from typing import Any

from app.ingestion.processor import ProcessedDocument


@dataclass
class Chunk:
    """A single chunk of a processed document."""

    content: str
    chunk_index: int
    section_path: str | None = None
    page_number: int | None = None
    char_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


# Heading patterns: Markdown (#, ##), plain text (SECTION 1, 1.2 Title), etc.
HEADING_PATTERNS = [
    re.compile(r"^(#{1,6})\s+(.+)$"),  # Markdown headings
    re.compile(r"^(SECTION\s+\d+[.\d]*)\s*[:.\-]?\s*(.*)$", re.IGNORECASE),  # SECTION 1
    re.compile(r"^(\d+(?:\.\d+)*)\s+([A-Z][A-Za-z0-9\s\-]{2,})$"),  # 1.2 Title
    re.compile(r"^([A-Z][A-Z0-9\s\-]{3,})$"),  # ALL CAPS TITLE
]


class Chunker:
    """Split processed documents into semantic chunks."""

    def __init__(
        self,
        chunk_size: int = 1500,
        chunk_overlap: int = 150,
        min_chunk_size: int = 100,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size

    def chunk(self, doc: ProcessedDocument) -> list[Chunk]:
        """Chunk a processed document into semantic pieces."""
        sections = self._split_into_sections(doc.text)
        chunks: list[Chunk] = []

        for section_path, section_text in sections:
            section_chunks = self._chunk_text(section_text)
            for i, text in enumerate(section_chunks):
                chunks.append(
                    Chunk(
                        content=text,
                        chunk_index=len(chunks),
                        section_path=section_path,
                        char_count=len(text),
                        metadata={
                            "title": doc.title,
                            "source_uri": doc.source_uri,
                            "source_type": doc.source_type,
                            "doc_type": doc.doc_type,
                            "department": doc.department,
                            "author": doc.author,
                            "version": doc.version,
                            "authority": doc.authority,
                            "effective_date": (
                                doc.effective_date.isoformat() if doc.effective_date else None
                            ),
                            "expiration_date": (
                                doc.expiration_date.isoformat() if doc.expiration_date else None
                            ),
                        },
                    )
                )

        # If no chunks were produced (empty doc), create a single empty chunk
        if not chunks:
            chunks.append(
                Chunk(
                    content=doc.text,
                    chunk_index=0,
                    char_count=len(doc.text),
                    metadata={"title": doc.title, "source_uri": doc.source_uri},
                )
            )

        return chunks

    def _split_into_sections(self, text: str) -> list[tuple[str | None, str]]:
        """Split text into sections by headings."""
        lines = text.split("\n")
        sections: list[tuple[str | None, str]] = []
        current_path: list[str] = []
        current_lines: list[str] = []

        def flush() -> None:
            if current_lines:
                section_text = "\n".join(current_lines).strip()
                if section_text:
                    sections.append(("/".join(current_path) if current_path else None, section_text))
                current_lines.clear()

        for line in lines:
            heading = self._detect_heading(line)
            if heading is not None:
                flush()
                level, title = heading
                # Trim path to heading level
                current_path = current_path[: level - 1] if level > 1 else []
                current_path.append(title.strip())
            else:
                current_lines.append(line)

        flush()
        return sections

    def _detect_heading(self, line: str) -> tuple[int, str] | None:
        """Detect if a line is a heading. Returns (level, title) or None."""
        stripped = line.strip()
        if not stripped:
            return None

        for pattern in HEADING_PATTERNS:
            match = pattern.match(stripped)
            if match:
                if pattern is HEADING_PATTERNS[0]:
                    # Markdown: level = number of #
                    level = len(match.group(1))
                    return level, match.group(2)
                if pattern is HEADING_PATTERNS[1]:
                    return 1, match.group(0)
                if pattern is HEADING_PATTERNS[2]:
                    # Numbered: level = number of dot-separated parts
                    level = len(match.group(1).split("."))
                    return level, match.group(0)
                if pattern is HEADING_PATTERNS[3]:
                    return 1, match.group(0)

        return None

    def _chunk_text(self, text: str) -> list[str]:
        """Split text into chunks of approximately chunk_size chars."""
        if len(text) <= self.chunk_size:
            return [text] if text.strip() else []

        chunks: list[str] = []
        start = 0
        text_len = len(text)

        while start < text_len:
            end = min(start + self.chunk_size, text_len)

            # Try to break at a paragraph or sentence boundary
            if end < text_len:
                # Look for paragraph break
                para_break = text.rfind("\n\n", start + self.min_chunk_size, end)
                if para_break != -1 and para_break > start:
                    end = para_break
                else:
                    # Look for sentence boundary
                    sentence_break = max(
                        text.rfind(". ", start + self.min_chunk_size, end),
                        text.rfind("? ", start + self.min_chunk_size, end),
                        text.rfind("! ", start + self.min_chunk_size, end),
                    )
                    if sentence_break != -1 and sentence_break > start:
                        end = sentence_break + 1

            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)

            # Move start with overlap
            start = max(end - self.chunk_overlap, start + 1)

        return chunks