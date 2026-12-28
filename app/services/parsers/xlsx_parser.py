"""Excel (.xlsx) multi-sheet parser with row-key formatting and safety row caps."""

from datetime import date, datetime
from io import BytesIO
from typing import Any

from openpyxl import load_workbook

from app.core.config import settings
from app.services.parsers.base import (
    BaseParser,
    DocumentParseError,
    ParsedDocument,
    assemble_document,
    clean_text,
)
from app.services.parsers.xlsx_table import split_table


def _format_cell_value(value: Any) -> str:
    """Format Excel cell values into compact, human-searchable strings."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "예" if value else "아니오"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M") if value.hour or value.minute else value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float):
        if value.is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return clean_text(str(value)).replace("\n", " ")


class XlsxParser(BaseParser):
    """Parses `.xlsx` workbooks mapping sheet name -> `section_title` and index -> `page_number`.

    Uses `read_only=True` and `data_only=True` to evaluate cached formula results safely
    with bounded memory, enforcing `MAX_XLSX_ROWS` per sheet against zip/row bombs.
    """

    supported_extensions = (".xlsx",)

    def __init__(self, max_rows: int | None = None) -> None:
        self._max_rows = max_rows

    def parse(self, content: bytes, filename: str) -> ParsedDocument:
        max_rows = self._max_rows if self._max_rows is not None else settings.MAX_XLSX_ROWS
        wb = None
        try:
            wb = load_workbook(BytesIO(content), data_only=True, read_only=True)
        except Exception as exc:
            raise DocumentParseError(f"XLSX 파일을 읽을 수 없습니다: {exc}") from exc

        raw_sections: list[tuple[int | None, str | None, str]] = []
        total_sheets = len(wb.worksheets)

        try:
            for sheet_idx, sheet in enumerate(wb.worksheets, start=1):
                sheet_name = sheet.title.strip() or f"Sheet {sheet_idx}"
                lines: list[str] = []
                data_row_count = 0
                truncated = False

                preamble, header_row, data_rows = split_table(sheet.iter_rows(values_only=True))
                if header_row is None:
                    continue

                # Report titles and notes above the table stay searchable.
                for row in preamble:
                    lines.append(" | ".join(v for v in map(_format_cell_value, row) if v))

                # Trim trailing empty header columns to avoid noisy empty labels.
                header_cells = [_format_cell_value(cell) for cell in header_row]
                last_non_empty = max((i for i, v in enumerate(header_cells) if v), default=0)
                headers = [
                    header_cells[i] or f"열{i + 1}" for i in range(last_non_empty + 1)
                ]
                lines.append(f"[시트: {sheet_name}] 컬럼: " + " | ".join(headers))

                for row in data_rows:
                    formatted = [_format_cell_value(cell) for cell in row]
                    if not any(formatted):
                        continue

                    data_row_count += 1
                    if data_row_count > max_rows:
                        truncated = True
                        break

                    pairs: list[str] = []
                    for col_idx, col_name in enumerate(headers):
                        val = formatted[col_idx] if col_idx < len(formatted) else ""
                        if val:
                            pairs.append(f"{col_name}: {val}")
                    if pairs:
                        lines.append(" | ".join(pairs))

                if truncated:
                    lines.append(f"(안전을 위해 상위 {max_rows:,}행까지만 인덱싱되었습니다.)")

                if lines:
                    raw_sections.append((sheet_idx, sheet_name, "\n".join(lines)))
        finally:
            wb.close()

        return assemble_document(filename, "xlsx", total_sheets or 1, raw_sections)
