"""Automatic sheet-level statistical profiling and Chart.js dataset builder for `.xlsx` files."""

from datetime import date, datetime
from pathlib import Path
import re
import statistics
from typing import Any

from openpyxl import load_workbook

from app.schemas.schemas import (
    ChartDataset,
    ExcelAnalyticsResponse,
    NumericColumnStats,
    SheetAnalytics,
)
from app.services.parsers.base import DocumentParseError
from app.services.parsers.xlsx_table import split_table

_TEMPORAL_HEADER_RE = re.compile(r"(월|일|년|분기|날짜|기간|date|month|year|day|quarter|week|time)", re.IGNORECASE)
_TEMPORAL_VALUE_RE = re.compile(r"^\d{4}[-/.]\d{1,2}([-/.]\d{1,2})?$|^Q[1-4]|^\d{1,2}월$")

# Whole-number columns that label rows rather than measure something.
_IDENTIFIER_HEADER_RE = re.compile(
    r"(사번|학번|순번|연번|번호|코드|연락처|전화)$|^(no|id|code)\.?$|[\s_-](no|id|code)\.?$",
    re.IGNORECASE,
)
_CALENDAR_HEADERS: tuple[tuple[re.Pattern[str], int, int], ...] = (
    (re.compile(r"^(회계\s*)?(연도|년도|년|fiscal year|year)$", re.IGNORECASE), 1900, 2200),
    (re.compile(r"^(분기|quarter)$", re.IGNORECASE), 1, 4),
    (re.compile(r"^(월|month)$", re.IGNORECASE), 1, 12),
    (re.compile(r"^(일|day)$", re.IGNORECASE), 1, 31),
)


def _is_calendar_column(header: str, numbers: list[float]) -> bool:
    """Detect year/quarter/month/day columns, which are labels even though they hold numbers."""
    return any(
        pattern.search(header) and all(n.is_integer() and low <= n <= high for n in numbers)
        for pattern, low, high in _CALENDAR_HEADERS
    )


def _is_identifier_column(header: str, numbers: list[float]) -> bool:
    return bool(_IDENTIFIER_HEADER_RE.search(header)) and all(n.is_integer() for n in numbers)


def _is_number(value: Any) -> bool:
    """Return True for numeric Excel values while explicitly excluding booleans."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _format_label(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _format_preview_value(value: Any) -> str | int | float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "예" if value else "아니오"
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float):
        return int(value) if value.is_integer() else round(value, 2)
    if isinstance(value, int):
        return value
    return str(value).strip()


def _build_charts(
    columns: list[str],
    data_rows: list[list[Any]],
    numeric_col_indices: list[int],
    identifier_col_indices: list[int],
) -> list[ChartDataset]:
    """Automatically pair a label column with numeric metrics into up to 2 chart datasets."""
    if not data_rows or not numeric_col_indices:
        return []

    # Prefer names and dates as labels; fall back to identifiers such as employee numbers.
    label_candidates = [i for i in range(len(columns)) if i not in set(numeric_col_indices)]
    label_idx = next(
        (i for i in label_candidates if i not in set(identifier_col_indices)),
        label_candidates[0] if label_candidates else 0,
    )
    label_name = columns[label_idx]
    raw_labels = [_format_label(row[label_idx]) or f"행 {idx + 1}" for idx, row in enumerate(data_rows)]

    is_temporal = bool(_TEMPORAL_HEADER_RE.search(label_name)) or (
        len(raw_labels) >= 2 and sum(1 for lbl in raw_labels if _TEMPORAL_VALUE_RE.match(lbl)) >= len(raw_labels) * 0.6
    )

    charts: list[ChartDataset] = []
    primary_idx = numeric_col_indices[0]
    primary_col = columns[primary_idx]

    # Aggregate duplicate labels preserving insertion order.
    aggregated: dict[str, float] = {}
    for idx, row in enumerate(data_rows):
        val = row[primary_idx]
        if not _is_number(val):
            continue
        lbl = raw_labels[idx]
        aggregated[lbl] = aggregated.get(lbl, 0.0) + float(val)

    if aggregated:
        labels = list(aggregated.keys())
        values = [round(aggregated[k], 2) for k in labels]
        if len(labels) > 12:
            top_items = sorted(zip(labels, values), key=lambda x: x[1], reverse=True)
            head = top_items[:11]
            other_sum = round(sum(v for _, v in top_items[11:]), 2)
            labels = [k for k, _ in head] + ["기타"]
            values = [v for _, v in head] + [other_sum]

        charts.append(
            ChartDataset(
                title=f"{label_name}별 {primary_col} 추이" if is_temporal else f"{label_name}별 {primary_col}",
                chart_type="line" if is_temporal and len(labels) >= 3 else "bar",
                label_column=label_name,
                value_column=primary_col,
                labels=labels,
                values=values,
            )
        )

    # Secondary chart: doughnut share for a second numeric metric (or primary share).
    secondary_idx = numeric_col_indices[1] if len(numeric_col_indices) >= 2 else primary_idx
    secondary_col = columns[secondary_idx]
    sec_agg: dict[str, float] = {}
    for idx, row in enumerate(data_rows):
        val = row[secondary_idx]
        if not _is_number(val) or float(val) < 0:
            continue
        lbl = raw_labels[idx]
        sec_agg[lbl] = sec_agg.get(lbl, 0.0) + float(val)

    if sec_agg:
        pairs = sorted(sec_agg.items(), key=lambda x: x[1], reverse=True)
        if len(pairs) > 8:
            head = pairs[:7]
            other_sum = round(sum(v for _, v in pairs[7:]), 2)
            s_labels = [k for k, _ in head] + ["기타"]
            s_values = [round(v, 2) for _, v in head] + [other_sum]
        else:
            s_labels = [k for k, _ in pairs]
            s_values = [round(v, 2) for _, v in pairs]

        charts.append(
            ChartDataset(
                title=f"{secondary_col} 비중 분포",
                chart_type="doughnut",
                label_column=label_name,
                value_column=secondary_col,
                labels=s_labels,
                values=s_values,
            )
        )

    return charts


def profile_xlsx_file(
    file_path: Path,
    document_id: int,
    filename: str,
    max_rows: int = 5000,
    preview_limit: int = 20,
) -> ExcelAnalyticsResponse:
    """Profile every non-empty sheet of an `.xlsx` file into KPI stats, charts, and preview rows."""
    if not file_path.exists():
        raise DocumentParseError("원본 엑셀 파일을 디스크에서 찾을 수 없습니다.")

    wb = None
    try:
        wb = load_workbook(str(file_path), data_only=True, read_only=True)
    except Exception as exc:
        raise DocumentParseError(f"엑셀 파일을 분석할 수 없습니다: {exc}") from exc

    sheets_out: list[SheetAnalytics] = []
    try:
        for sheet_idx, sheet in enumerate(wb.worksheets, start=1):
            data_rows: list[list[Any]] = []
            truncated = False

            _, header_row, table_rows = split_table(sheet.iter_rows(values_only=True))
            if header_row is None:
                continue
            last_idx = max(
                i for i, cell in enumerate(header_row) if cell is not None and str(cell).strip() != ""
            )
            headers = [
                (_format_label(header_row[i]) or f"열{i + 1}") for i in range(last_idx + 1)
            ]

            for row in table_rows:
                if len(data_rows) >= max_rows:
                    truncated = True
                    break

                normalized_row = [row[i] if i < len(row) else None for i in range(len(headers))]
                data_rows.append(normalized_row)

            total_rows = len(data_rows)
            total_cols = len(headers)
            total_cells = total_rows * total_cols
            missing_cells = 0
            numeric_stats: list[NumericColumnStats] = []
            numeric_indices: list[int] = []
            identifier_indices: list[int] = []

            for col_idx, col_name in enumerate(headers):
                col_values = [r[col_idx] for r in data_rows]
                col_missing = sum(
                    1 for v in col_values if v is None or (isinstance(v, str) and v.strip() == "")
                )
                missing_cells += col_missing

                nums = [float(v) for v in col_values if _is_number(v)]
                non_empty_count = total_rows - col_missing
                # Treat column as numeric when at least 60% of non-empty values are numbers.
                if nums and non_empty_count > 0 and (len(nums) / non_empty_count) >= 0.6:
                    if _is_calendar_column(col_name, nums):
                        continue
                    if _is_identifier_column(col_name, nums):
                        identifier_indices.append(col_idx)
                        continue
                    numeric_indices.append(col_idx)
                    numeric_stats.append(
                        NumericColumnStats(
                            column=col_name,
                            count=len(nums),
                            missing=col_missing,
                            sum=round(sum(nums), 2),
                            mean=round(statistics.fmean(nums), 2),
                            median=round(statistics.median(nums), 2),
                            min=round(min(nums), 2),
                            max=round(max(nums), 2),
                        )
                    )

            missing_ratio = round((missing_cells / total_cells) * 100, 2) if total_cells > 0 else 0.0
            charts = _build_charts(headers, data_rows, numeric_indices, identifier_indices)
            preview_rows = [
                [_format_preview_value(cell) for cell in row]
                for row in data_rows[:preview_limit]
            ]

            sheets_out.append(
                SheetAnalytics(
                    sheet_name=sheet.title.strip() or f"Sheet {sheet_idx}",
                    sheet_index=sheet_idx,
                    total_rows=total_rows,
                    total_columns=total_cols,
                    missing_cells=missing_cells,
                    missing_ratio=missing_ratio,
                    truncated=truncated,
                    columns=headers,
                    numeric_stats=numeric_stats,
                    charts=charts,
                    preview_rows=preview_rows,
                )
            )
    finally:
        wb.close()

    if not sheets_out:
        raise DocumentParseError("분석할 수 있는 데이터가 포함된 시트가 없습니다.")

    return ExcelAnalyticsResponse(
        document_id=document_id,
        filename=filename,
        total_sheets=len(sheets_out),
        sheets=sheets_out,
    )
