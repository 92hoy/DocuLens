"""Parsers for PDF, Markdown, and plain-text documents."""

from io import BytesIO
import re
import unicodedata

from pypdf import PdfReader

from app.services.parsers.base import (
    BaseParser,
    DocumentParseError,
    ParsedDocument,
    assemble_document,
    clean_text,
    decode_text_bytes,
)

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def _extract_pdf_heading(page_text: str, page_number: int) -> str:
    for line in page_text.splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        if 3 <= len(candidate) <= 80 and not candidate.endswith("."):
            return candidate
        break
    return f"Page {page_number}"


class PdfParser(BaseParser):
    """Extracts page-by-page text from PDFs while isolating per-page decoding errors."""

    supported_extensions = (".pdf",)

    def parse(self, content: bytes, filename: str) -> ParsedDocument:
        try:
            reader = PdfReader(BytesIO(content))
        except Exception as exc:
            raise DocumentParseError(f"PDF 파일을 읽을 수 없습니다: {exc}") from exc

        # An empty password opens PDFs that only restrict printing or editing.
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentParseError("암호가 걸린 PDF입니다. 암호를 해제한 뒤 다시 추가해 주세요.")

        total_pages = len(reader.pages)
        if total_pages == 0:
            raise DocumentParseError("PDF에 페이지가 없습니다.")

        raw_sections: list[tuple[int | None, str | None, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            try:
                extracted = page.extract_text() or ""
            except Exception:
                continue
            cleaned = clean_text(extracted)
            if not cleaned:
                continue
            raw_sections.append((idx, _extract_pdf_heading(cleaned, idx), cleaned))

        return assemble_document(filename, "pdf", total_pages, raw_sections)


class MarkdownParser(BaseParser):
    """Splits Markdown by `#`/`##`/`###` headings preserving a compact 2-level breadcrumb."""

    supported_extensions = (".md",)

    def parse(self, content: bytes, filename: str) -> ParsedDocument:
        decoded = decode_text_bytes(content).replace("\r\n", "\n").replace("\r", "\n")
        decoded = unicodedata.normalize("NFC", decoded.replace("\x00", ""))

        heading_stack: list[tuple[int, str]] = []
        current_title = "개요"
        buffer: list[str] = []
        raw_sections: list[tuple[int | None, str | None, str]] = []

        def flush() -> None:
            text = clean_text("\n".join(buffer))
            buffer.clear()
            if text:
                raw_sections.append((1, current_title, text))

        for line in decoded.split("\n"):
            match = _HEADING_RE.match(line.strip())
            if match:
                flush()
                level = len(match.group(1))
                title = match.group(2).strip()
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, title))
                current_title = " > ".join(item[1] for item in heading_stack[-2:])[:255]
            else:
                buffer.append(line)

        flush()
        return assemble_document(filename, "md", 1, raw_sections)


class TxtParser(BaseParser):
    """Decodes plain-text documents across UTF-8 and Korean legacy encodings."""

    supported_extensions = (".txt",)

    def parse(self, content: bytes, filename: str) -> ParsedDocument:
        decoded = clean_text(decode_text_bytes(content))
        if not decoded:
            raise DocumentParseError("TXT 문서가 비어 있거나 읽을 수 없습니다.")
        return assemble_document(filename, "txt", 1, [(1, "본문", decoded)])
