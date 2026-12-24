from pathlib import Path

import pytest

from app.services.chunker import chunk_document
from app.services.parser import DocumentParseError, parse_bytes, parse_file

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_docs"


def test_parse_markdown_extracts_sections_and_breadcrumbs():
    md_bytes = (
        "# 장애 대응 매뉴얼\n\n"
        "전체 개요 텍스트입니다.\n\n"
        "## 탐지 단계\n\n"
        "알림 수신 후 5분 이내에 온콜 엔지니어가 확인합니다.\n\n"
        "### 상황실 개설\n\n"
        "전용 채널을 열고 IC를 지정합니다.\n"
    ).encode("utf-8")

    parsed = parse_bytes(md_bytes, "guide.md")

    assert parsed.file_type == "md"
    assert parsed.page_count == 1
    assert len(parsed.sections) == 3
    assert parsed.sections[0].section_title == "장애 대응 매뉴얼"
    assert "탐지 단계" in (parsed.sections[1].section_title or "")
    assert "상황실 개설" in (parsed.sections[2].section_title or "")
    for sec in parsed.sections:
        assert parsed.raw_text[sec.char_start : sec.char_end] == sec.text


def test_parse_txt_document():
    content = "로컬 문서 검색 테스트 문서입니다.\n두 번째 줄입니다.".encode("utf-8")
    parsed = parse_bytes(content, "notes.txt")
    assert parsed.file_type == "txt"
    assert parsed.page_count == 1
    assert parsed.sections[0].section_title == "본문"
    assert "두 번째 줄" in parsed.raw_text


def test_parse_sample_pdf_multipage():
    pdf_path = SAMPLE_DIR / "platform_sla_handbook.pdf"
    assert pdf_path.exists(), "Sample PDF must be generated before running tests."

    parsed = parse_file(pdf_path)
    assert parsed.file_type == "pdf"
    assert parsed.page_count == 3
    assert len(parsed.sections) == 3
    assert [sec.page_number for sec in parsed.sections] == [1, 2, 3]
    assert "SLA" in parsed.raw_text
    assert "Rate Limit" in parsed.raw_text
    assert "Rollback" in parsed.raw_text


def test_parse_invalid_inputs_raise_error():
    with pytest.raises(DocumentParseError):
        parse_bytes(b"", "empty.txt")

    with pytest.raises(DocumentParseError):
        parse_bytes(b"hello", "image.png")

    with pytest.raises(DocumentParseError):
        parse_bytes(b"not a valid pdf binary", "broken.pdf")

    with pytest.raises(DocumentParseError):
        parse_bytes(b"   \n\n  ", "blank.md")


def test_chunker_preserves_offsets_and_overlap():
    paragraphs = [
        f"문단 {i} 입니다. 이 문단은 청킹 경계와 오버랩을 검증하기 위한 충분히 긴 샘플 문장입니다."
        for i in range(12)
    ]
    md = "# 테스트 문서\n\n" + "\n\n".join(paragraphs)
    parsed = parse_bytes(md.encode("utf-8"), "long.md")

    chunks = chunk_document(parsed, chunk_size=180, chunk_overlap=50)
    assert len(chunks) >= 3

    for idx, chunk in enumerate(chunks):
        assert chunk.chunk_index == idx
        assert chunk.section_title == "테스트 문서"
        assert chunk.char_end > chunk.char_start
        assert parsed.raw_text[chunk.char_start : chunk.char_end] == chunk.content
        assert chunk.token_count > 0

    # Verify consecutive chunks overlap in character offsets or stay monotonic.
    for prev, curr in zip(chunks, chunks[1:]):
        assert curr.char_start >= prev.char_start
        assert curr.char_start < prev.char_end, "Expected overlap between adjacent chunks."
