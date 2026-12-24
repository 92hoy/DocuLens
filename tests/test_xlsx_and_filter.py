from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
import pytest

from app.services.parser import DocumentParseError, parse_bytes, parse_file
from app.services.parsers.xlsx_parser import XlsxParser

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_docs"


def _make_xlsx_bytes(builder) -> bytes:
    wb = Workbook()
    builder(wb)
    buf = BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_parse_sample_xlsx_multisheet():
    path = SAMPLE_DIR / "q4_service_metrics.xlsx"
    assert path.exists(), "Sample XLSX must exist."

    parsed = parse_file(path)
    assert parsed.file_type == "xlsx"
    assert parsed.page_count == 2
    assert len(parsed.sections) == 2
    assert parsed.sections[0].section_title == "월별_서비스_지표"
    assert parsed.sections[0].page_number == 1
    assert parsed.sections[1].section_title == "부서별_운영비"
    assert parsed.sections[1].page_number == 2
    assert "월: 2026-12 | 매출액(만원): 23,400" in parsed.raw_text
    assert "부서명: AI검색팀 | 인건비(만원): 3,800" in parsed.raw_text


def test_xlsx_row_cap_and_error_handling():
    def build_large(wb):
        ws = wb.active
        ws.title = "대용량"
        ws.append(["항목", "값"])
        for i in range(15):
            ws.append([f"item-{i}", i * 10])

    data = _make_xlsx_bytes(build_large)
    parser = XlsxParser(max_rows=5)
    parsed = parser.parse(data, "large.xlsx")
    assert "item-4" in parsed.raw_text
    assert "item-10" not in parsed.raw_text
    assert "5행까지만 인덱싱" in parsed.raw_text

    with pytest.raises(DocumentParseError):
        parse_bytes(b"not an excel file", "broken.xlsx")

    empty_xlsx = _make_xlsx_bytes(lambda wb: None)
    with pytest.raises(DocumentParseError):
        parse_bytes(empty_xlsx, "empty.xlsx")


def test_search_file_types_filter_accuracy(isolated_env):
    client = isolated_env["client"]

    # Filter strictly to xlsx
    xlsx_res = client.post(
        "/api/search",
        json={"query": "매출액 트래픽", "file_types": ["xlsx"]},
    )
    assert xlsx_res.status_code == 200
    assert xlsx_res.json()["total_hits"] >= 1
    assert all(r["file_type"] == "xlsx" for r in xlsx_res.json()["results"])

    # Filter strictly to docx with uppercase/dot normalization
    docx_res = client.post(
        "/api/search",
        json={"query": "릴리스 일정", "file_types": [".DOCX"]},
    )
    assert docx_res.status_code == 200
    assert docx_res.json()["total_hits"] >= 1
    assert all(r["file_type"] == "docx" for r in docx_res.json()["results"])

    # Filter strictly to pdf for Korean query should not return md docs
    pdf_res = client.post(
        "/api/search",
        json={"query": "장애 대응 절차", "file_types": ["pdf"]},
    )
    assert pdf_res.status_code == 200
    assert all(r["file_type"] == "pdf" for r in pdf_res.json()["results"])

    # Combined multi-extension filter
    multi_res = client.post(
        "/api/search",
        json={"query": "성능 목표 SLA", "file_types": ["pdf", "docx"]},
    )
    assert multi_res.status_code == 200
    assert all(r["file_type"] in {"pdf", "docx"} for r in multi_res.json()["results"])
