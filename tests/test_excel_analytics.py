from io import BytesIO
from pathlib import Path

from openpyxl import Workbook

from app.services.excel_analytics import profile_xlsx_file

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_docs"


def test_profile_sample_xlsx_accuracy():
    path = SAMPLE_DIR / "q4_service_metrics.xlsx"
    result = profile_xlsx_file(path, document_id=1, filename=path.name)

    assert result.total_sheets == 2
    s1 = result.sheets[0]
    assert s1.sheet_name == "월별_서비스_지표"
    assert s1.total_rows == 6
    assert s1.total_columns == 5
    assert s1.missing_cells == 0
    assert s1.missing_ratio == 0.0

    revenue_stat = next(st for st in s1.numeric_stats if st.column == "매출액(만원)")
    expected_sum = 14200 + 15800 + 16900 + 18450 + 20100 + 23400
    assert revenue_stat.sum == expected_sum
    assert revenue_stat.min == 14200
    assert revenue_stat.max == 23400
    assert round(revenue_stat.mean, 1) == round(expected_sum / 6, 1)
    assert len(s1.charts) == 2
    assert s1.charts[0].chart_type == "line"  # Temporal header "월"
    assert s1.charts[1].chart_type == "doughnut"
    assert len(s1.preview_rows) == 6


def test_profile_missing_values_and_preview_limit(tmp_path: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "테스트"
    ws.append(["카테고리", "금액", "여부"])
    for i in range(25):
        val = None if i % 5 == 0 else i * 10
        ws.append([f"C{i}", val, True if i % 2 == 0 else False])
    file_path = tmp_path / "missing.xlsx"
    wb.save(str(file_path))
    wb.close()

    res = profile_xlsx_file(file_path, document_id=2, filename="missing.xlsx", preview_limit=20)
    sheet = res.sheets[0]
    assert sheet.total_rows == 25
    assert len(sheet.preview_rows) == 20
    assert sheet.missing_cells == 5
    assert sheet.missing_ratio == round((5 / (25 * 3)) * 100, 2)
    # Boolean column must NOT be profiled as numeric
    assert all(st.column != "여부" for st in sheet.numeric_stats)


def test_analytics_api_endpoints(isolated_env):
    client = isolated_env["client"]
    docs = client.get("/api/documents").json()["documents"]
    xlsx_doc = next(d for d in docs if d["file_type"] == "xlsx")
    md_doc = next(d for d in docs if d["file_type"] == "md")

    ok_res = client.get(f"/api/documents/{xlsx_doc['id']}/analytics")
    assert ok_res.status_code == 200
    payload = ok_res.json()
    assert payload["total_sheets"] == 2
    assert payload["sheets"][0]["charts"]

    # Non-xlsx returns 400 with clear message
    bad_res = client.get(f"/api/documents/{md_doc['id']}/analytics")
    assert bad_res.status_code == 400
    assert "XLSX" in bad_res.json()["detail"] or "엑셀" in bad_res.json()["detail"]

    # Missing doc returns 404
    assert client.get("/api/documents/99999/analytics").status_code == 404
