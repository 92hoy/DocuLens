"""Backwards-compatible facade exposing the modular parser registry."""

from pathlib import Path

from app.services.parsers.base import DocumentParseError, ParsedDocument, ParsedSection
from app.services.parsers.registry import parser_registry

SUPPORTED_EXTENSIONS = parser_registry.supported_extensions


def parse_bytes(content: bytes, filename: str) -> ParsedDocument:
    """Parse raw document bytes via the registered format parser."""
    return parser_registry.parse_bytes(content, filename)


def parse_file(file_path: Path, filename: str | None = None) -> ParsedDocument:
    """Read a document from disk and parse it via the registered format parser."""
    return parser_registry.parse_file(file_path, filename)


__all__ = [
    "SUPPORTED_EXTENSIONS",
    "DocumentParseError",
    "ParsedDocument",
    "ParsedSection",
    "parse_bytes",
    "parse_file",
    "parser_registry",
]
