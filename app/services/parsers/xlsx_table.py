"""Shared worksheet helpers that locate the real table header below report titles and notes."""

from collections.abc import Iterable, Iterator
from datetime import date
from itertools import chain
from typing import Any

HEADER_SCAN_ROWS = 15
_MIN_HEADER_FILL = 0.6


def _is_blank(value: Any) -> bool:
    return value is None or str(value).strip() == ""


def _filled(row: tuple[Any, ...]) -> list[Any]:
    return [cell for cell in row if not _is_blank(cell)]


def _is_text_row(row: tuple[Any, ...]) -> bool:
    return not any(isinstance(cell, (bool, int, float, date)) for cell in _filled(row))


def _find_header_index(rows: list[tuple[Any, ...]]) -> int:
    """Return the position of the header row, skipping sparse title/unit/date rows above it."""
    widths = [len(_filled(row)) for row in rows]
    widest = max(widths)
    if widest < 2:
        return 0

    needed = max(2, widest * _MIN_HEADER_FILL)
    index = next(i for i, width in enumerate(widths) if width >= needed)

    # A wide metadata row ("작성일 | 2026-12-28") may still precede a fuller, all-text header.
    while (
        index + 2 < len(rows)
        and widths[index + 1] > widths[index]
        and _is_text_row(rows[index + 1])
        and not _is_text_row(rows[index + 2])
    ):
        index += 1

    # Without any text the row is data, so keep the first row as the header.
    if index > 0 and not any(isinstance(cell, str) for cell in _filled(rows[index])):
        return 0
    return index


def split_table(
    rows: Iterable[tuple[Any, ...]],
) -> tuple[list[tuple[Any, ...]], tuple[Any, ...] | None, Iterator[tuple[Any, ...]]]:
    """Split sheet rows into `(preamble_rows, header_row, data_rows)`, dropping blank rows.

    Only the first `HEADER_SCAN_ROWS` rows are buffered; data rows stay lazily streamed.
    """
    non_blank = (row for row in rows if _filled(row))
    head = [row for _, row in zip(range(HEADER_SCAN_ROWS), non_blank)]
    if not head:
        return [], None, iter(())
    index = _find_header_index(head)
    return head[:index], head[index], chain(head[index + 1 :], non_blank)
