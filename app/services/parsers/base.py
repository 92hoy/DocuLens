"""Base parser contract and shared normalization helpers for DocuLens parsers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import re
import unicodedata


class DocumentParseError(Exception):
    """Raised when a document cannot be decoded or yields no extractable text."""


@dataclass(slots=True)
class ParsedSection:
    """Logical section extracted from a document with exact offsets into raw_text."""

    page_number: int | None
    section_title: str | None
    text: str
    char_start: int
    char_end: int


@dataclass(slots=True)
class ParsedDocument:
    """Normalized parsing result consumed by the chunker and persistence layer."""

    filename: str
    file_type: str
    raw_text: str
    page_count: int
    sections: list[ParsedSection] = field(default_factory=list)


def clean_text(text: str) -> str:
    """Normalize line endings, strip null/invalid UTF-8 bytes, and collapse excess whitespace."""
    if not text:
        return ""
    cleaned = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    cleaned = cleaned.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")
    cleaned = unicodedata.normalize("NFC", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def decode_text_bytes(content: bytes) -> str:
    """Decode raw bytes trying UTF-8 first, then Korean legacy encodings safely."""
    for encoding in ("utf-8-sig", "utf-8", "cp949", "euc-kr", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def assemble_document(
    filename: str,
    file_type: str,
    page_count: int,
    raw_sections: list[tuple[int | None, str | None, str]],
) -> ParsedDocument:
    """Assemble (page_number, section_title, text) tuples into a ParsedDocument with exact offsets.

    Guarantees the invariant `parsed.raw_text[s.char_start:s.char_end] == s.text` for every section.
    """
    sections: list[ParsedSection] = []
    parts: list[str] = []
    cursor = 0

    for page_number, section_title, raw_text in raw_sections:
        cleaned = clean_text(raw_text)
        if not cleaned:
            continue
        if parts:
            parts.append("\n\n")
            cursor += 2
        start = cursor
        parts.append(cleaned)
        cursor += len(cleaned)
        end = cursor
        sections.append(
            ParsedSection(
                page_number=page_number,
                section_title=(section_title or "")[:255] or None,
                text=cleaned,
                char_start=start,
                char_end=end,
            )
        )

    joined = "".join(parts)
    if not joined.strip() or not sections:
        raise DocumentParseError(f"{file_type.upper()} 문서에서 추출 가능한 텍스트가 없습니다.")

    return ParsedDocument(
        filename=filename,
        file_type=file_type,
        raw_text=joined,
        page_count=max(1, page_count),
        sections=sections,
    )


class BaseParser(ABC):
    """Strategy interface implemented by every document format parser."""

    supported_extensions: tuple[str, ...] = ()

    @abstractmethod
    def parse(self, content: bytes, filename: str) -> ParsedDocument:
        """Parse raw file bytes into a normalized ParsedDocument.

        Raises:
            DocumentParseError: If the file is corrupt, empty, or contains no extractable text.
        """
