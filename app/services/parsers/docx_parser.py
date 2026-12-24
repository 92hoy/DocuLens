"""Word (.docx) document parser preserving heading hierarchy and table row/column context."""

from io import BytesIO
import re

from docx import Document as DocxDocument
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.services.parsers.base import (
    BaseParser,
    DocumentParseError,
    ParsedDocument,
    assemble_document,
    clean_text,
)

_HEADING_STYLE_RE = re.compile(r"^(?:heading|제목)\s*([1-3])$", re.IGNORECASE)


def _heading_level(paragraph: Paragraph) -> int | None:
    """Detect Word Heading 1–3 style names across English and Korean Word templates."""
    style_name = (paragraph.style.name if paragraph.style and paragraph.style.name else "").strip()
    match = _HEADING_STYLE_RE.match(style_name)
    if match:
        return int(match.group(1))
    return None


def _format_table(table: Table) -> str:
    """Serialize a Word table row-by-row preserving header-to-cell semantic pairing."""
    rows_data: list[list[str]] = []
    for row in table.rows:
        cells = [clean_text(cell.text).replace("\n", " ") for cell in row.cells]
        if any(cells):
            rows_data.append(cells)

    if not rows_data:
        return ""

    # Treat the first row as header when it has >= 2 non-empty values and data rows follow.
    lines: list[str] = []
    if len(rows_data) >= 2 and sum(1 for c in rows_data[0] if c) >= 2:
        headers = rows_data[0]
        lines.append("[표] " + " | ".join(h or f"열{i+1}" for i, h in enumerate(headers)))
        for row_cells in rows_data[1:]:
            pairs: list[str] = []
            for idx, value in enumerate(row_cells):
                if not value:
                    continue
                col_name = headers[idx] if idx < len(headers) and headers[idx] else f"열{idx+1}"
                pairs.append(f"{col_name}: {value}")
            if pairs:
                lines.append(" | ".join(pairs))
    else:
        for row_cells in rows_data:
            non_empty = [c for c in row_cells if c]
            if non_empty:
                lines.append(" | ".join(non_empty))

    return "\n".join(lines)


class DocxParser(BaseParser):
    """Parses `.docx` files iterating XML body elements in true reading order.

    Iterating `doc.element.body` directly ensures tables stay attached to the exact
    preceding `Heading 1`–`Heading 3` section instead of being grouped at document end.
    """

    supported_extensions = (".docx",)

    def parse(self, content: bytes, filename: str) -> ParsedDocument:
        try:
            doc = DocxDocument(BytesIO(content))
        except Exception as exc:
            raise DocumentParseError(f"DOCX 파일을 읽을 수 없습니다: {exc}") from exc

        heading_stack: list[tuple[int, str]] = []
        current_title = "개요"
        buffer: list[str] = []
        raw_sections: list[tuple[int | None, str | None, str]] = []

        def flush() -> None:
            if not buffer:
                return
            block = clean_text("\n\n".join(buffer))
            buffer.clear()
            if block:
                raw_sections.append((1, current_title, block))

        for child in doc.element.body.iterchildren():
            if isinstance(child, CT_P):
                para = Paragraph(child, doc)
                text = clean_text(para.text)
                if not text:
                    continue
                level = _heading_level(para)
                if level is not None:
                    flush()
                    while heading_stack and heading_stack[-1][0] >= level:
                        heading_stack.pop()
                    heading_stack.append((level, text))
                    current_title = " > ".join(item[1] for item in heading_stack[-2:])[:255]
                else:
                    buffer.append(text)
            elif isinstance(child, CT_Tbl):
                table = Table(child, doc)
                table_text = _format_table(table)
                if table_text:
                    buffer.append(table_text)

        flush()
        return assemble_document(filename, "docx", 1, raw_sections)
