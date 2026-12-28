"""Extensible parser registry implementing a strategy dispatcher by file extension."""

import logging
from pathlib import Path

from app.services.parsers.base import BaseParser, DocumentParseError, ParsedDocument
from app.services.parsers.docx_parser import DocxParser
from app.services.parsers.text_parsers import MarkdownParser, PdfParser, TxtParser
from app.services.parsers.xlsx_parser import XlsxParser

logger = logging.getLogger(__name__)


class ParserRegistry:
    """Maps lowercase file extensions (e.g. '.pdf') to BaseParser strategy instances."""

    def __init__(self) -> None:
        self._parsers: dict[str, BaseParser] = {}

    def register(self, parser: BaseParser) -> None:
        for ext in parser.supported_extensions:
            normalized = ext.lower() if ext.startswith(".") else f".{ext.lower()}"
            self._parsers[normalized] = parser

    @property
    def supported_extensions(self) -> frozenset[str]:
        return frozenset(self._parsers.keys())

    def get_parser(self, filename: str) -> BaseParser:
        ext = Path(filename).suffix.lower()
        parser = self._parsers.get(ext)
        if parser is None:
            allowed = ", ".join(sorted(self._parsers.keys()))
            raise DocumentParseError(
                f"지원하지 않는 파일 형식입니다 ({ext or '확장자 없음'}). 지원 형식: {allowed}"
            )
        return parser

    def parse_bytes(self, content: bytes, filename: str) -> ParsedDocument:
        if not content:
            raise DocumentParseError("빈 파일은 업로드할 수 없습니다.")
        parser = self.get_parser(filename)
        try:
            return parser.parse(content, filename)
        except DocumentParseError:
            raise
        except Exception as exc:
            # One damaged file must never abort a whole upload batch or folder sync.
            logger.warning("Unexpected parser failure for %s", filename, exc_info=True)
            raise DocumentParseError("파일이 손상되었거나 지원하지 않는 구조라 읽을 수 없습니다.") from exc

    def parse_file(self, file_path: Path, filename: str | None = None) -> ParsedDocument:
        target_name = filename or file_path.name
        return self.parse_bytes(file_path.read_bytes(), target_name)


def build_default_registry() -> ParserRegistry:
    registry = ParserRegistry()
    registry.register(PdfParser())
    registry.register(MarkdownParser())
    registry.register(TxtParser())
    registry.register(DocxParser())
    registry.register(XlsxParser())
    return registry


parser_registry = build_default_registry()
