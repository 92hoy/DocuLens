"""Generate realistic sample Office documents (.docx) for DocuLens auto-seeding."""

from pathlib import Path

from docx import Document


def generate_sample_docx(output_path: Path) -> None:
    doc = Document()

    doc.add_heading("DocuLens v2.0 제품 릴리스 명세서", level=1)
    doc.add_paragraph(
        "본 문서는 DocuLens v2.0 오피스 문서 통합 및 지능형 검색 고도화 릴리스의 "
        "핵심 기능 범위, 마일스톤 일정, 성능 목표를 정의합니다."
    )

    doc.add_heading("핵심 기능 범위", level=2)
    doc.add_paragraph(
        "v2.0 릴리스는 엔터프라이즈 지식 베이스의 실무 활용도를 높이기 위해 "
        "Word(.docx) 및 Excel(.xlsx) 문서 파싱, 확장자 기반 정밀 필터링, "
        "별점 피드백 학습형 리랭킹을 포함합니다."
    )

    doc.add_heading("릴리스 일정 및 담당 팀", level=3)
    schedule = doc.add_table(rows=5, cols=4)
    schedule.style = "Table Grid"
    headers = ["마일스톤", "목표 일정", "담당 팀", "완료 기준"]
    for col_idx, text in enumerate(headers):
        schedule.rows[0].cells[col_idx].text = text

    rows = [
        ("Stage 1: DOCX 지원", "2026-Q4 1주차", "문서 파이프라인팀", "헤딩 계층 및 표 추출 정확도 100%"),
        ("Stage 2: XLSX 및 필터", "2026-Q4 2주차", "검색 엔진팀", "멀티시트 파싱 및 확장자 필터 API 검증"),
        ("Stage 3: 엑셀 지표 차트", "2026-Q4 3주차", "프런트엔드팀", "시트별 KPI·Chart.js 대시보드 모달 출시"),
        ("Stage 4: 피드백 리랭킹", "2026-Q4 4주차", "AI 랭킹팀", "별점 1~5점 Boost/Penalty 및 추천 alpha 학습"),
    ]
    for row_idx, values in enumerate(rows, start=1):
        for col_idx, val in enumerate(values):
            schedule.rows[row_idx].cells[col_idx].text = val

    doc.add_heading("성능 및 품질 목표", level=2)
    metrics = doc.add_table(rows=4, cols=3)
    metrics.style = "Table Grid"
    metric_headers = ["지표 항목", "목표치", "측정 조건"]
    for col_idx, text in enumerate(metric_headers):
        metrics.rows[0].cells[col_idx].text = text

    metric_rows = [
        ("DOCX 파싱 속도", "1.5초 이내", "표 5개 포함 2MB 문서 기준"),
        ("하이브리드 검색 지연(p95)", "120ms 이내", "청크 5,000개 로컬 SQLite 환경"),
        ("XSS 차단율", "100%", "서버 이스케이프 및 클라이언트 DOM Allowlist 이중 방어"),
    ]
    for row_idx, values in enumerate(metric_rows, start=1):
        for col_idx, val in enumerate(values):
            metrics.rows[row_idx].cells[col_idx].text = val

    doc.add_heading("운영 전환 및 롤백 기준", level=2)
    doc.add_paragraph(
        "배포 직후 헬스 체크(/api/health) 및 골든 쿼리 검증에서 오류율이 1%를 초과하면 "
        "즉시 이전 컨테이너 이미지 태그로 롤백하고 48시간 이내에 사후 분석 문서를 작성합니다."
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))


def generate_sample_xlsx(output_path: Path) -> None:
    from openpyxl import Workbook

    wb = Workbook()

    ws1 = wb.active
    ws1.title = "월별_서비스_지표"
    ws1.append(["월", "매출액(만원)", "트래픽(만건)", "전환율(%)", "장애건수"])
    ws1.append(["2026-07", 14200, 310, 3.2, 2])
    ws1.append(["2026-08", 15800, 348, 3.4, 1])
    ws1.append(["2026-09", 16900, 372, 3.6, 1])
    ws1.append(["2026-10", 18450, 415, 3.9, 0])
    ws1.append(["2026-11", 20100, 462, 4.1, 1])
    ws1.append(["2026-12", 23400, 520, 4.4, 0])

    ws2 = wb.create_sheet(title="부서별_운영비")
    ws2.append(["부서명", "인건비(만원)", "클라우드비용(만원)", "보안도구(만원)", "총예산(만원)"])
    ws2.append(["플랫폼엔지니어링", 4200, 1850, 320, 6370])
    ws2.append(["AI검색팀", 3800, 1420, 210, 5430])
    ws2.append(["데이터인프라팀", 3100, 2100, 290, 5490])
    ws2.append(["보안운영팀", 2600, 480, 640, 3720])
    ws2.append(["프로덕트디자인팀", 2200, 220, 110, 2530])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(output_path))


if __name__ == "__main__":
    sample_dir = Path(__file__).resolve().parent.parent / "sample_docs"
    docx_target = sample_dir / "product_release_spec.docx"
    xlsx_target = sample_dir / "q4_service_metrics.xlsx"
    generate_sample_docx(docx_target)
    generate_sample_xlsx(xlsx_target)
    print(f"Generated {docx_target} ({docx_target.stat().st_size} bytes)")
    print(f"Generated {xlsx_target} ({xlsx_target.stat().st_size} bytes)")
