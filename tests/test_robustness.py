"""Regression tests for damaged files, duplicates, offline assets, and cross-site requests."""

from io import BytesIO
from pathlib import Path
import re

from openpyxl import Workbook
from pypdf import PdfReader, PdfWriter
import pytest

from app.core.config import settings
from app.services.excel_analytics import profile_xlsx_file
from app.services.parser import DocumentParseError, parse_bytes, parser_registry

ROOT_DIR = Path(__file__).resolve().parent.parent
SAMPLE_DIR = ROOT_DIR / "sample_docs"


def _encrypted_pdf(user_password: str, owner_password: str | None = None) -> bytes:
    writer = PdfWriter()
    for page in PdfReader(str(SAMPLE_DIR / "platform_sla_handbook.pdf")).pages:
        writer.add_page(page)
    writer.encrypt(user_password, owner_password, algorithm="AES-256")
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def _xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    for row in rows:
        wb.active.append(row)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _profile(tmp_path: Path, rows: list[list]):
    path = tmp_path / "sheet.xlsx"
    path.write_bytes(_xlsx(rows))
    return profile_xlsx_file(path, document_id=1, filename=path.name).sheets[0]


def _upload(client, *files: tuple[str, bytes], **kwargs):
    return client.post(
        "/api/documents/upload", files=[("files", (name, data)) for name, data in files], **kwargs
    )


def _search(client, query: str, **kwargs) -> dict:
    return client.post("/api/search", json={"query": query, **kwargs}).json()


@pytest.fixture()
def synced_folder(isolated_env, tmp_path, monkeypatch):
    root = tmp_path / "watched"
    root.mkdir()
    monkeypatch.setattr(settings, "ALLOWED_SCAN_ROOTS", str(root))
    return isolated_env["client"], root


# --- Damaged and password-protected files ---


def test_password_pdf_is_reported_and_other_files_stay_searchable(isolated_env):
    client = isolated_env["client"]
    res = _upload(
        client, ("ok.txt", "유니콘벤치 전용 자료".encode()), ("locked.pdf", _encrypted_pdf("secret"))
    )
    assert res.status_code == 201
    assert [d["filename"] for d in res.json()["uploaded"]] == ["ok.txt"]
    assert "암호" in res.json()["errors"][0]["reason"]
    assert _search(client, "유니콘벤치")["total_hits"] == 1


def test_pdf_with_only_owner_password_is_readable():
    parsed = parse_bytes(_encrypted_pdf("", "owner"), "print_locked.pdf")
    assert "SLA" in parsed.raw_text


def test_password_pdf_does_not_stop_folder_sync(synced_folder):
    client, root = synced_folder
    (root / "a_locked.pdf").write_bytes(_encrypted_pdf("secret"))
    (root / "b.txt").write_text("정상 문서입니다", encoding="utf-8")
    res = client.post("/api/folders", json={"folder_path": str(root)})
    assert res.status_code == 201
    assert res.json()["added"] == 1
    assert any("a_locked.pdf" in e and "암호" in e for e in res.json()["errors"])


def test_unexpected_parser_crash_becomes_parse_error(monkeypatch):
    def _boom(*_):
        raise RuntimeError("boom")

    monkeypatch.setattr(parser_registry.get_parser("a.txt"), "parse", _boom, raising=False)
    with pytest.raises(DocumentParseError):
        parse_bytes(b"text", "a.txt")


# --- Excel table detection ---


def test_title_rows_above_table_are_skipped_but_searchable(tmp_path):
    rows = [["2026년 부서별 매출 보고서"], [], ["작성일", "2026-12-28"], ["부서", "매출", "비용"],
            ["영업", 100, 50], ["개발", 200, 80]]
    sheet = _profile(tmp_path, rows)
    assert sheet.columns == ["부서", "매출", "비용"]
    assert sheet.total_rows == 2
    assert sheet.numeric_stats[0].sum == 300

    text = parse_bytes(_xlsx(rows), "report.xlsx").raw_text
    assert "2026년 부서별 매출 보고서" in text
    assert "부서: 영업 | 매출: 100 | 비용: 50" in text


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([["부서", None, "비용"], ["영업", "x", 50]], ["부서", "열2", "비용"]),
        ([["이름", None, "메모"], ["a", "b", "c"], ["d", "e", "f"]], ["이름", "열2", "메모"]),
        ([["실적"], ["구분", 2024, 2025], ["매출", 1, 2]], ["구분", "2024", "2025"]),
        ([["메모"], ["첫 줄"], ["둘째 줄"]], ["메모"]),
    ],
)
def test_header_detection_edge_cases(tmp_path, rows, expected):
    assert _profile(tmp_path, rows).columns == expected


def test_year_and_identifier_columns_are_labels_not_metrics(tmp_path):
    sheet = _profile(
        tmp_path, [["사번", "연도", "매출"]] + [[1000 + i, 2022 + i, i * 10] for i in range(5)]
    )
    assert [s.column for s in sheet.numeric_stats] == ["매출"]
    assert sheet.charts[0].label_column == "연도"
    assert sheet.charts[0].value_column == "매출"
    # A measure that merely mentions a month must still be profiled.
    monthly = _profile(tmp_path, [["부서", "월 매출"], ["영업", 5], ["개발", 7]])
    assert [s.column for s in monthly.numeric_stats] == ["월 매출"]


# --- Search quality ---


def test_weak_match_is_not_shown_as_full_match(isolated_env):
    client = isolated_env["client"]
    strong = _search(client, "배포 전 보안 체크리스트")["results"]
    assert strong[0]["score_percent"] >= 90
    assert [r["score_percent"] for r in strong] == sorted(
        (r["score_percent"] for r in strong), reverse=True
    )
    for item in _search(client, "점심 메뉴 추천")["results"]:
        assert item["score_percent"] < 50


def test_duplicate_upload_is_rejected(isolated_env):
    client = isolated_env["client"]
    data = "중복 확인용 휴가 규정".encode()
    assert _upload(client, ("a.txt", data)).status_code == 201
    again = _upload(client, ("b.txt", data))
    assert again.status_code == 409
    assert "a.txt" in again.json()["detail"]


def test_same_file_from_folder_and_upload_is_listed_once(synced_folder):
    client, root = synced_folder
    data = "드래곤프루트 구매 절차".encode()
    (root / "copy.txt").write_bytes(data)
    client.post("/api/folders", json={"folder_path": str(root)})
    uploaded = _upload(client, ("mine.txt", data)).json()["uploaded"][0]
    assert _search(client, "드래곤프루트")["total_hits"] == 1
    # Either copy must still be found when it is the only selected document.
    assert _search(client, "드래곤프루트", document_ids=[uploaded["id"]])["total_hits"] == 1


# --- Rating retention ---


def test_ratings_follow_edited_passage_and_drop_with_removed_one(synced_folder):
    client, root = synced_folder
    path = root / "rule.txt"
    path.write_text("프로젝트 예산 승인 절차 안내", encoding="utf-8")
    folder_id = client.post("/api/folders", json={"folder_path": str(root)}).json()["folder_id"]
    hit = next(r for r in _search(client, "예산 승인 절차")["results"] if r["filename"] == "rule.txt")
    client.post(
        "/api/feedback",
        json={"query": "예산 승인 절차", "document_id": hit["document_id"],
              "chunk_id": hit["chunk_id"], "rating": 5, "bm25_score": 1, "tfidf_score": 1},
    )

    def total() -> int:
        return client.get("/api/feedback/stats").json()["total_feedbacks"]

    path.write_text("프로젝트 예산 승인 절차 안내 (개정)", encoding="utf-8")
    assert client.post(f"/api/folders/{folder_id}/sync").json()["updated"] == 1
    assert total() == 1
    edited = next(r for r in _search(client, "예산 승인 절차")["results"] if r["filename"] == "rule.txt")
    assert "개정" in edited["content"]
    assert edited["feedback_boost"] > 0.2  # Chunk-level boost, not only the document-level one.

    path.write_text("Completely unrelated cafeteria menu", encoding="utf-8")
    client.post(f"/api/folders/{folder_id}/sync")
    assert total() == 0


# --- Offline assets and cross-site protection ---


def test_pages_load_no_external_assets(isolated_env):
    client = isolated_env["client"]
    for page in ("/", "/docs"):
        html = client.get(page).text
        assets = re.findall(r"<(?:script|link)[^>]+(?:src|href)=\"([^\"]+)\"", html)
        assert assets
        for url in assets:
            assert url.startswith(("/static/", "data:")), url
            if url.startswith("/static/"):
                assert client.get(url).status_code == 200, url


def test_cross_site_writes_are_blocked(isolated_env, monkeypatch):
    client = isolated_env["client"]
    file = ("x.txt", "외부 사이트가 보낸 문서".encode())
    for origin in ("https://evil.example", "null"):
        assert _upload(client, file, headers={"Origin": origin}).status_code == 403
    assert _upload(client, file, headers={"Origin": "http://testserver"}).status_code == 201

    monkeypatch.setattr(settings, "ALLOWED_ORIGINS", "https://docs.example.com/")
    res = client.post(
        "/api/search", json={"query": "보안"}, headers={"Origin": "https://docs.example.com"}
    )
    assert res.status_code == 200
