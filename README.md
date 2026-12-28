# DocuLens

> **"내 컴퓨터의 PDF·워드·엑셀·마크다운 문서를 한곳에 모아두고, 질문만 하면 핵심 요약과 정확한 출처(페이지·하이라이트), 엑셀 자동 차트까지 5초 만에 찾아주는 로컬 지식 검색 포털입니다."**

[![CI](https://github.com/92hoy/DocuLens/actions/workflows/ci.yml/badge.svg)](https://github.com/92hoy/DocuLens/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Pytest](https://img.shields.io/badge/Tests-49%20passed-10B981?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## ⚡ 1분 만에 바로 실행하기

복잡한 명령어나 API 키 발급이 전혀 필요 없습니다. **Python 3.11 이상**만 설치되어 있으면 아래 한 단계로 설치부터 브라우저 실행까지 자동으로 끝납니다.

### macOS / Linux

```bash
git clone https://github.com/92hoy/DocuLens.git && cd DocuLens && ./start.sh
```

### Windows

1. 페이지 상단의 **`Code` → `Download ZIP`** 으로 압축을 풉니다 (또는 `git clone`).
2. 폴더 안의 **`start.bat`** 파일을 **더블클릭**합니다.
3. 잠시 기다리면 기본 브라우저에서 `http://127.0.0.1:8000` 화면이 자동으로 열립니다.

> 💡 **종료 방법**: 실행된 검은 터미널 창에서 `Ctrl + C`를 누르거나 창을 닫으면 깔끔하게 종료됩니다.  
> 💡 **처음 켜자마자 체험하기**: 샘플 문서 6종(규정·온보딩·Word 명세서·Excel 실적표·PDF 핸드북)이 자동으로 들어 있어 바로 질문해 볼 수 있습니다.

<details>
<summary>🛠️ 개발자용 수동 설치 · Docker · 테스트 매뉴얼 펼치기</summary>

<br/>

#### 1) 수동 가상환경 설치 & 실행

```bash
git clone https://github.com/92hoy/DocuLens.git
cd DocuLens

# macOS / Linux
python3 -m venv .venv && source .venv/bin/activate
# Windows (PowerShell)
# python -m venv .venv && .\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

- 웹 화면: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- API 문서 (Swagger UI): [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- 헬스 체크: [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health)

#### 2) Docker로 실행

```bash
docker build -t doculens:latest .
docker run --rm -p 8000:8000 -v $(pwd)/data:/app/data doculens:latest
```

#### 3) 자동 테스트 실행

```bash
pytest -v
```

</details>

---

## 📸 한눈에 보기

| 라이트 모드 (안내 배너 · `?` 툴팁 · 5점 피드백) | 다크 모드 (파일 종류 필터 · 문맥 확장) |
| :---: | :---: |
| ![DocuLens Light Mode](docs/images/doculens-light.png) | ![DocuLens Dark Mode](docs/images/doculens-dark.png) |

<p align="center">
  <strong>📊 엑셀 자동 지표 · 차트 대시보드 (<code>q4_service_metrics.xlsx</code>)</strong>
</p>

<p align="center">
  <img src="docs/images/doculens-analytics.png" alt="DocuLens Excel Auto-Analytics Dashboard" width="90%" />
</p>

---

## 🤔 왜 만들었나요?

| 기존 업무의 불편함 | DocuLens를 쓰면 달라지는 점 |
| :--- | :--- |
| 폴더를 5개씩 열어가며 파일명과 내용을 일일이 찾아야 함 | **한 줄 질문**으로 PDF·워드·엑셀·마크다운·TXT 전체를 동시에 검색 |
| AI 챗봇에 사내 문서를 올리려니 보안·유출이 걱정됨 | **외부 API·서버 전송 0건**, 100% 내 컴퓨터 안에서만 안전하게 처리 |
| 긴 문서를 다 읽지 않고 핵심만 확인하고 싶음 | **인라인 출처 번호(`[1]`, `[2]`)가 달린 핵심 요약**과 형광펜 하이라이트 제공 |
| 엑셀 파일 열어서 합계·평균 계산하고 차트 그리기가 번거로움 | **'📊 지표 보기'** 클릭 한 번으로 KPI·기초통계·차트 2종 자동 생성 |
| 검색할 때마다 같은 문서를 또 찾는 수고로움이 있음 | **별점(1~5점)**만 남기면 다음 비슷한 검색에서 도움이 된 문서가 위로 상승 |

---

## 💡 실제 사용 예시

### 1. 사내 규정 · 인수인계 문서 빠른 검색 (HR · 신규 입사자)
- `onboarding_guide.md`, `security_deployment_policy.md`, `product_release_spec.docx` 등을 올려두고 **"신규 입사자 개발 환경 세팅"** 또는 **"배포 전 보안 체크리스트"** 처럼 편하게 질문하세요.
- 핵심 요약과 함께 **어느 파일 몇 페이지/섹션에 적혀 있는지** 바로 하이라이트로 보여줍니다.

### 2. 엑셀 매출 · 운영비 자동 차트 분석 (기획 · 영업 · 운영)
- 월별 매출이나 부서별 예산이 담긴 `.xlsx` 파일을 올리고 옆에 뜨는 **`📊 지표 보기`** 버튼을 누르세요.
- 시트별 탭 전환, 합계·평균·중앙값·결측률 요약표, 추이(라인/막대) 및 비중(도넛) 차트, 상위 20행 미리보기가 즉시 열립니다.

### 3. 내 PC 프로젝트 폴더 통째로 연결해 검색 (팀 공용 · 개발)
- 좌측 상단 **`로컬 폴더 연동`** 탭에서 허용된 폴더 경로를 한 번 등록하면 하위 폴더 안의 모든 지원 문서를 한꺼번에 가져옵니다.
- 문서가 추가·수정·삭제되면 **`↻` 버튼** 한 번으로 바뀐 파일만 골라 빠르게 반영합니다.

---

## ✨ 핵심 기능 한눈에 보기

| 기능 | 무엇을 해주나요? | 이런 분께 좋아요 |
| :--- | :--- | :--- |
| **원클릭 실행기** | `start.sh` / `start.bat` 실행만으로 설치·브라우저 오픈까지 자동 처리 | 터미널이 낯선 비개발자 · HR · 운영팀 |
| **5종 문서 통합 검색** | PDF · DOCX(표 포함) · XLSX(멀티시트) · MD · TXT 동시 검색 | 여러 형식의 업무 문서를 다루는 모든 팀 |
| **파일 종류 필터 칩** | `전체 / PDF / DOCX / XLSX / MD / TXT` 원클릭 필터링 | 원하는 형식의 자료만 빠르게 거르고 싶은 분 |
| **쉬운 `?` 툴팁 & 설정** | 전문 용어 대신 `단어 우선 ↔ 문맥 우선` 슬라이더와 `?` 설명 제공 | 처음 써보는 신규 사용자 |
| **근거 요약 & 형광펜** | `[1]` 출처 점프 + `<mark>` 하이라이트 + 전후 문맥 펼치기 | 보고서·규정에서 정확한 근거를 찾아야 하는 분 |
| **📊 엑셀 자동 차트** | 숫자 컬럼 자동 탐지 → KPI · 통계표 · Chart.js 그래프 생성 | 매출·예산·실적 엑셀을 자주 보는 기획/영업팀 |
| **⭐ 별점 학습 랭킹** | 1~5점 평가로 다음 비슷한 검색의 순위와 단어/문맥 비율 자동 개선 | 자주 찾는 핵심 문서를 빠르게 띄우고 싶은 분 |
| **안전한 폴더 동기화** | `ALLOWED_SCAN_ROOTS` 내부 폴더만 재귀 스캔, 경로 이탈·링크 탈출 차단 | 보안이 중요한 사내 로컬 환경 사용자 |

---

## 🏗️ 아키텍처 & 기술 상세

<details>
<summary>📂 개발자 · 기술 면접관용 아키텍처, 보안 설정, API 명세 펼치기</summary>

<br/>

### 시스템 아키텍처

![DocuLens Architecture](docs/images/architecture.png)

> 청킹 전략, BM25+TF-IDF 결합 수식, 피드백 리랭킹 수학적 모델, 보안 가드레일 상세는 [ARCHITECTURE.md](ARCHITECTURE.md)를 참고하세요.

### 지원 포맷 및 파서 레지스트리

| 포맷 | 파서 | 핵심 동작 |
| :---: | :--- | :--- |
| `PDF` | `PdfParser` | `pypdf` 페이지별 추출 (`page_number` 보존, 오류 페이지 격리, 암호 PDF는 안내 후 제외) |
| `DOCX` | `DocxParser` | XML 본문 순서대로 `Heading 1~3` 및 표(`컬럼: 값`) 교차 추출 |
| `XLSX` | `XlsxParser` | `data_only=True`, 시트명→`section_title`, 제목줄 아래 표 머리글 자동 탐지, `MAX_XLSX_ROWS` 상한 |
| `MD` | `MarkdownParser` | `#`~`###` 2단계 브레드크럼 섹션 추출 |
| `TXT` | `TxtParser` | UTF-8 / CP949 / EUC-KR 자동 디코딩 |

### 주요 환경변수 및 보안 설정 (`.env.example`)

| 환경변수 | 기본값 | 설명 |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///./data/doculens.db` | 로컬 SQLite DB 경로 |
| `MAX_UPLOAD_SIZE_MB` / `MAX_FILE_SIZE_MB` | `15` | 업로드·폴더 스캔 단일 파일 크기 상한 (MB) |
| `MAX_XLSX_ROWS` | `5000` | 엑셀 시트당 파싱·프로파일링 최대 행 수 |
| `ALLOWED_SCAN_ROOTS` | `./sample_docs,./data` | 로컬 폴더 동기화를 허용할 루트 디렉터리(쉼표 구분) |
| `MAX_SCAN_FILES` | `200` | 단일 폴더 동기화 최대 스캔 파일 수 |
| `ALLOWED_ORIGINS` | (비어 있음) | 쓰기 요청을 추가로 허용할 출처(쉼표 구분). `Host`를 바꾸는 프록시 뒤에서만 필요 |
| `DEFAULT_TOP_K` / `DEFAULT_ALPHA` | `5` / `0.55` | 기본 반환 문서 조각 수 및 단어↔문맥 가중치 |
| `AUTO_SEED_SAMPLE_DOCS` | `true` | 빈 DB 최초 기동 시 샘플 문서 6종 자동 시딩 |

### API 엔드포인트 요약

| Method | Endpoint | 태그 | 설명 |
| :--- | :--- | :---: | :--- |
| `GET` | `/` | UI | DocuLens 웹 포털 |
| `GET` | `/docs` | Docs | OpenAPI / Swagger UI |
| `POST` | `/api/search` | Search | 하이브리드 검색 (`file_types`, `document_ids`, `alpha`, `use_feedback_rerank`) |
| `POST` | `/api/documents/upload` | Documents | 멀티포맷 파일 업로드 및 즉시 인덱싱 |
| `GET` | `/api/documents` | Documents | 등록 문서 목록 조회 |
| `GET` | `/api/documents/{id}` | Documents | 문서 상세 및 원문 조회 |
| `GET` | `/api/documents/{id}/chunks` | Documents | 문서 조각(청크) 분할 목록 조회 |
| `GET` | `/api/documents/{id}/analytics` | Documents | 엑셀(`.xlsx`) 자동 KPI·통계·차트 데이터 조회 |
| `DELETE` | `/api/documents/{id}` | Documents | 문서 삭제 및 인덱스 즉시 갱신 |
| `POST` | `/api/feedback` | Feedback | 1~5점 별점 저장 및 추천 가중치 학습 |
| `GET` | `/api/feedback/stats` | Feedback | 누적 피드백 통계 및 추천 `alpha` 조회 |
| `GET` | `/api/folders` | Folders | 연결된 로컬 폴더 및 안전 허용 폴더 조회 |
| `POST` | `/api/folders` | Folders | 로컬 폴더 연결 및 재귀 증분 동기화 |
| `POST` | `/api/folders/{id}/sync` | Folders | 등록 폴더 증분 재동기화 (SHA-256 해시 비교) |
| `DELETE` | `/api/folders/{id}` | Folders | 폴더 연결 해제 및 동기화 문서 일괄 정리 |
| `GET` | `/api/stats` | System | 문서/조각/검색 통계 및 최근 검색어 |
| `GET` | `/api/health` | System | 서비스 상태 확인 |

### 폴더 구조

```text
DocuLens/
├── start.sh                    # macOS / Linux 원클릭 실행 스크립트
├── start.bat                   # Windows 원클릭 실행 스크립트 (더블클릭)
├── app/
│   ├── api/                    # FastAPI 라우터 (documents, search, feedback, folders)
│   ├── core/config.py          # Pydantic Settings 보안·환경변수 설정
│   ├── db/database.py          # SQLAlchemy 2.0 엔진 & 안전한 컬럼 마이그레이션
│   ├── models/models.py        # Document, Chunk, SearchLog, SearchFeedback, WatchedFolder
│   ├── schemas/schemas.py      # Pydantic v2 요청·응답 스키마
│   ├── services/
│   │   ├── parsers/            # BaseParser 전략 레지스트리 (PDF/DOCX/XLSX/MD/TXT)
│   │   ├── ingestion.py        # 공통 문서 저장·청크 교체 헬퍼
│   │   ├── chunker.py          # 문단·문장 경계 보존 청커
│   │   ├── search_engine.py    # BM25 + TF-IDF 하이브리드 검색 엔진
│   │   ├── excel_analytics.py  # 엑셀 자동 지표 프로파일링 엔진
│   │   ├── feedback_ranker.py  # 별점(1~5점) 리랭킹 & 적응형 alpha 학습기
│   │   ├── folder_sync.py      # 보안 검증 + 재귀 SHA-256 증분 동기화
│   │   ├── highlighter.py      # XSS 안전 <mark> 하이라이터
│   │   └── summarizer.py       # BaseSummarizer ABC & 로컬 핵심 요약기
│   ├── static/                 # app.js, analytics.js, folders.js, tooltips.js, styles.css, vendor/(로컬 번들)
│   └── templates/index.html    # 웹 포털 (외부 CDN 없음)
├── frontend/                   # Tailwind 빌드 설정 (빌드 방법: app/static/vendor/README.md)
├── sample_docs/                # 샘플 문서 6종 (MD 3, PDF 1, DOCX 1, XLSX 1)
├── docs/images/                # README 스크린샷 및 아키텍처 다이어그램
├── tests/                      # pytest 자동 테스트 (49개)
├── Dockerfile
├── ARCHITECTURE.md
└── LICENSE
```

### LLM(OpenAI / Gemini) RAG 확장 가이드

`app/services/summarizer.py`의 `BaseSummarizer` ABC만 구현해 `search_engine.set_summarizer(...)`로 교체하면 검색 엔진 수정 없이 생성형 RAG로 즉시 확장할 수 있습니다.

```python
from app.schemas.schemas import SummaryResult, SummarySentence
from app.services.search_engine import search_engine
from app.services.summarizer import BaseSummarizer, HitForSummary


class LLMSummarizer(BaseSummarizer):
    engine_name = "llm-rag-v1"

    def summarize(self, query: str, hits: list[HitForSummary]) -> SummaryResult:
        context = "\n\n".join(
            f"[{h.rank}] {h.filename} ({h.section_title}):\n{h.content}" for h in hits
        )
        # TODO: OpenAI / Gemini SDK 호출
        answer = "여기에 LLM 응답과 [1], [2] 출처 번호를 연결합니다."
        return SummaryResult(
            text=answer,
            sentences=[SummarySentence(text=answer, citations=[h.rank for h in hits[:2]])],
            engine=self.engine_name,
        )


search_engine.set_summarizer(LLMSummarizer())
```

### 트러블슈팅

- **Windows에서 Python이 없다고 나올 때**: [python.org](https://www.python.org/downloads/)에서 Python 3.11+ 설치 시 **"Add Python to PATH"** 옵션을 꼭 체크하세요.
- **macOS에서 `./start.sh` 권한 오류**: `chmod +x start.sh` 후 다시 `./start.sh`를 실행하세요.
- **폴더 연결 시 `403` 오류가 날 때**: `.env`의 `ALLOWED_SCAN_ROOTS` 안에 있는 경로인지, 경로에 `..`나 외부 심볼릭 링크가 없는지 확인하세요.
- **샘플 문서를 처음 상태로 되돌리고 싶을 때**: `data/doculens.db`를 삭제하고 다시 실행하면 6종 샘플 문서가 자동 복구됩니다.

</details>

---

## 라이선스

이 프로젝트는 [MIT License](LICENSE)를 따릅니다.
