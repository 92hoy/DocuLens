from io import BytesIO
from pathlib import Path

from docx import Document as DocxDocument
import pytest

from app.services.chunker import chunk_document
from app.services.parser import DocumentParseError, parse_bytes, parse_file

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_docs"


def _make_docx_bytes(builder) -> bytes:
    doc = DocxDocument()
    builder(doc)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_parse_sample_docx_headings_and_tables():
    path = SAMPLE_DIR / "product_release_spec.docx"
    assert path.exists(), "Sample DOCX must exist."

    parsed = parse_file(path)
    assert parsed.file_type == "docx"
    assert parsed.page_count == 1
    titles = [s.section_title for s in parsed.sections]
    assert any("릴리스 일정" in (t or "") for t in titles)
    assert any("성능 및 품질 목표" in (t or "") for t in titles)
    # Table row/column pairing preserved
    assert "마일스톤: Stage 1: DOCX 지원" in parsed.raw_text
    assert "담당 팀: 문서 파이프라인팀" in parsed.raw_text
    assert "지표 항목: 하이브리드 검색 지연(p95)" in parsed.raw_text

    chunks = chunk_document(parsed, chunk_size=500, chunk_overlap=100)
    assert len(chunks) >= 2
    for c in chunks:
        assert parsed.raw_text[c.char_start : c.char_end] == c.content


def test_parse_docx_corrupt_and_empty_raise_error():
    with pytest.raises(DocumentParseError):
        parse_bytes(b"corrupt zip bytes", "broken.docx")

    empty_docx = _make_docx_bytes(lambda doc: None)
    with pytest.raises(DocumentParseError):
        parse_bytes(empty_docx, "empty.docx")


def test_docx_upload_and_search_api(isolated_env):
    client = isolated_env["client"]

    def build(doc):
        doc.add_heading("데이터 거버넌스 정책", level=1)
        doc.add_paragraph("민감 정보는 암호화하여 저장합니다.")
        doc.add_heading("보존 기간 표", level=2)
        tbl = doc.add_table(rows=2, cols=2)
        tbl.rows[0].cells[0].text = "데이터 유형"
        tbl.rows[0].cells[1].text = "보존 기간"
        tbl.rows[1].cells[0].text = "감사 로그"
        tbl.rows[1].cells[1].text = "365일"

    payload = _make_docx_bytes(build)
    res = client.post(
        "/api/documents/upload",
        files=[
            (
                "files",
                (
                    "governance.docx",
                    payload,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
            )
        ],
    )
    assert res.status_code == 201
    doc_id = res.json()["uploaded"][0]["id"]
    assert res.json()["uploaded"][0]["file_type"] == "docx"

    search_res = client.post("/api/search", json={"query": "감사 로그 보존 기간 365일"})
    assert search_res.status_code == 200
    hits = search_res.json()["results"]
    assert len(hits) >= 1
    assert hits[0]["document_id"] == doc_id
    assert hits[0]["file_type"] == "docx"
    assert "보존 기간 표" in (hits[0]["section_title"] or "")
    assert "<mark>" in hits[0]["highlighted_html"]
