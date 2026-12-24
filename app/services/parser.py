from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
import re
import unicodedata

from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt"}

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


class DocumentParseError(Exception):
    """Raised when a document cannot be decoded or yields no extractable text."""


@dataclass(slots=True)
class ParsedSection:
    page_number: int | None
    section_title: str | None
    text: str
    char_start: int
    char_end: int


@dataclass(slots=True)
class ParsedDocument:
    filename: str
    file_type: str
    raw_text: str
    page_count: int
    sections: list[ParsedSection] = field(default_factory=list)


def _clean_text(text: str) -> str:
    if not text:
        return ""
    cleaned = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    cleaned = cleaned.encode("utf-8", errors="ignore").decode("utf-8", errors="ignore")
    cleaned = unicodedata.normalize("NFC", cleaned)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _decode_text_bytes(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp949", "euc-kr", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _extract_pdf_heading(page_text: str, page_number: int) -> str:
    for line in page_text.splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        if 3 <= len(candidate) <= 80 and not candidate.endswith("."):
            return candidate
        break
    return f"Page {page_number}"


def _parse_pdf_bytes(content: bytes, filename: str) -> ParsedDocument:
    try:
        reader = PdfReader(BytesIO(content))
    except Exception as exc:
        raise DocumentParseError(f"PDF 파일을 읽을 수 없습니다: {exc}") from exc

    total_pages = len(reader.pages)
    if total_pages == 0:
        raise DocumentParseError("PDF에 페이지가 없습니다.")

    sections: list[ParsedSection] = []
    parts: list[str] = []
    cursor = 0

    for idx, page in enumerate(reader.pages, start=1):
        try:
            extracted = page.extract_text() or ""
        except Exception:
            continue
        cleaned = _clean_text(extracted)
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
                page_number=idx,
                section_title=_extract_pdf_heading(cleaned, idx),
                text=cleaned,
                char_start=start,
                char_end=end,
            )
        )

    raw_text = "".join(parts)
    if not raw_text.strip() or not sections:
        raise DocumentParseError("PDF에서 추출 가능한 텍스트가 없습니다.")

    return ParsedDocument(
        filename=filename,
        file_type="pdf",
        raw_text=raw_text,
        page_count=total_pages,
        sections=sections,
    )


def _parse_markdown_bytes(content: bytes, filename: str) -> ParsedDocument:
    decoded = _decode_text_bytes(content).replace("\r\n", "\n").replace("\r", "\n")
    decoded = decoded.replace("\x00", "")
    decoded = unicodedata.normalize("NFC", decoded)

    lines = decoded.split("\n")
    heading_stack: list[tuple[int, str]] = []
    current_title = "개요"
    buffer: list[str] = []
    raw_sections: list[tuple[str, str]] = []

    def flush() -> None:
        text = _clean_text("\n".join(buffer))
        buffer.clear()
        if text:
            raw_sections.append((current_title, text))

    for line in lines:
        match = _HEADING_RE.match(line.strip())
        if match:
            flush()
            level = len(match.group(1))
            title = match.group(2).strip()
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
            # Keep compact breadcrumb (up to top 2 levels for readability)
            breadcrumb = " > ".join(item[1] for item in heading_stack[-2:])
            current_title = breadcrumb[:255]
        else:
            buffer.append(line)

    flush()

    sections: list[ParsedSection] = []
    parts: list[str] = []
    cursor = 0

    for title, text in raw_sections:
        if parts:
            parts.append("\n\n")
            cursor += 2
        start = cursor
        parts.append(text)
        cursor += len(text)
        end = cursor
        sections.append(
            ParsedSection(
                page_number=1,
                section_title=title,
                text=text,
                char_start=start,
                char_end=end,
            )
        )

    raw_text = "".join(parts)
    if not raw_text.strip() or not sections:
        raise DocumentParseError("Markdown 문서에 추출 가능한 텍스트가 없습니다.")

    return ParsedDocument(
        filename=filename,
        file_type="md",
        raw_text=raw_text,
        page_count=1,
        sections=sections,
    )


def _parse_txt_bytes(content: bytes, filename: str) -> ParsedDocument:
    decoded = _clean_text(_decode_text_bytes(content))
    if not decoded:
        raise DocumentParseError("TXT 문서가 비어 있거나 읽을 수 없습니다.")

    section = ParsedSection(
        page_number=1,
        section_title="본문",
        text=decoded,
        char_start=0,
        char_end=len(decoded),
    )
    return ParsedDocument(
        filename=filename,
        file_type="txt",
        raw_text=decoded,
        page_count=1,
        sections=[section],
    )


def parse_bytes(content: bytes, filename: str) -> ParsedDocument:
    """Parse raw document bytes into structured sections with offsets."""
    if not content:
        raise DocumentParseError("빈 파일은 업로드할 수 없습니다.")

    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise DocumentParseError(
            f"지원하지 않는 파일 형식입니다 ({ext or '확장자 없음'}). 지원 형식: {allowed}"
        )

    if ext == ".pdf":
        return _parse_pdf_bytes(content, filename)
    if ext == ".md":
        return _parse_markdown_bytes(content, filename)
    return _parse_txt_bytes(content, filename)


def parse_file(file_path: Path, filename: str | None = None) -> ParsedDocument:
    """Read a file from disk and parse it using parse_bytes."""
    target_name = filename or file_path.name
    return parse_bytes(file_path.read_bytes(), target_name)
