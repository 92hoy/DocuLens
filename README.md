# DocuLens

> 외부 API 키 없이 100% 로컬에서 동작하는 **멀티포맷(PDF·DOCX·XLSX·MD·TXT) 지식 검색, 엑셀 지표 분석 & 출처 하이라이트 웹앱**

[![CI](https://github.com/92hoy/DocuLens/actions/workflows/ci.yml/badge.svg)](https://github.com/92hoy/DocuLens/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![pypdf](https://img.shields.io/badge/pypdf-5.1+-blue)](https://pypdf.readthedocs.io/)
[![scikit-learn](https://img.shields.io/badge/scikit--learn-1.5+-F7931E?logo=scikit-learn&logoColor=white)](https://scikit-learn.org/)
[![Pytest](https://img.shields.io/badge/Pytest-8.3+-0A9EDC?logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 목차

1. [프로젝트 소개 & 핵심 기능](#프로젝트-소개--핵심-기능)
2. [지원 문서 포맷](#지원-문서-포맷)
3. [📸 Screenshots](#-screenshots)
4. [아키텍처](#아키텍처)
5. [설치부터 실행까지 단계별 매뉴얼](#설치부터-실행까지-단계별-매뉴얼)
6. [보안 및 환경변수 설정](#보안-및-환경변수-설정)
7. [하이브리드 검색 & 피드백 리랭킹 원리](#하이브리드-검색--피드백-리랭킹-원리)
8. [API 엔드포인트 요약](#api-엔드포인트-요약)
9. [LLM(OpenAI/Gemini) RAG 확장 가이드](#llmopenaigemini-rag-확장-가이드)
10. [트러블슈팅](#트러블슈팅)

---

## 프로젝트 소개 & 핵심 기능

**DocuLens**는 사내 운영 매뉴얼, Word 기획서, Excel 지표 시트, PDF SLA 핸드북, Markdown 문서를 한 곳에서 안전하게 색인하고 **근거 기반 요약 + 출처 하이라이트 + 데이터 시각화**까지 제공하는 엔터프라이즈 지식 검색 포털입니다.

수 GB의 임베딩 모델 다운로드나 외부 LLM API 키 없이도 **한국어·영어 혼합 질의에서 높은 재현율과 정밀도**를 발휘하도록 설계되었습니다.

- **확장형 멀티포맷 파서 레지스트리 (`BaseParser` 전략 패턴)**: `.pdf`, `.docx`(Heading 1~3 + 본문/표 교차 읽기 순서 보존), `.xlsx`(멀티시트 `컬럼: 값` 구조화), `.md`, `.txt`를 통일된 [`ParserRegistry`](app/services/parsers/registry.py)로 처리합니다.
- **한·영 하이브리드 검색 엔진 + 확장자 필터**: `BM25Okapi`(공백 + 2-gram 복합 토크나이저)와 `TfidfVectorizer`(`char_wb` 2~4-gram)를 Min-Max 정규화 후 가중 결합하며, UI 포맷 필터 칩(`전체`, `PDF`, `DOCX`, `XLSX`, `MD`, `TXT`)과 문서 체크박스로 검색 범위를 즉시 좁힐 수 있습니다.
- **엑셀(`.xlsx`) 자동 지표 프로파일링 & Chart.js 대시보드**: 시트별 KPI(행/열 수, 결측률), 숫자 컬럼 기초 통계(합계/평균/중앙값/최소/최대), 자동 추천 Chart.js 차트 2종(막대·라인/도넛), 상위 20행 미리보기를 전용 모달에서 제공합니다.
- **별점(1~5점) 피드백 학습형 리랭킹**: 유사 검색어(Jaccard 유사도)에서 고평점(4~5점) 청크/문서는 가산점(Boost), 저평점(1~2점) 결과는 감점(Penalty)을 적용(`[-0.25, +0.25]` 클램핑)하며, 고평점 신호를 기반으로 추천 `alpha` 가중치를 베이지안 스무딩으로 점진 학습합니다.
- **안전한 로컬 폴더 재귀 스캔 & 증분 동기화**: 허용 루트(`ALLOWED_SCAN_ROOTS`) 내부 폴더의 하위 디렉터리를 `rglob`으로 스캔해 SHA-256 해시 기반으로 추가/갱신/삭제를 증분 반영합니다. 상위 경로 이동(`..`), 시스템 디렉터리, 허용 루트 외부 심볼릭 링크를 엄격히 차단합니다.
- **XSS-안전 출처 하이라이트 & 근거 기반 핵심 요약**: 서버 전체 HTML 이스케이프 + 클라이언트 Sanitizer Allowlist 이중 방어로 `<mark>` 하이라이트를 안전하게 렌더링하며, `[1]`, `[2]` 인라인 출처 번호가 붙은 핵심 요약을 자동 생성합니다.
- **초기 샘플 문서 6종 자동 시딩**: 최초 기동 직후 한국어 MD 3종, 3페이지 영문 PDF 1종, 제목+표 포함 DOCX 1종(`product_release_spec.docx`), 2시트 XLSX 1종(`q4_service_metrics.xlsx`)이 자동으로 인덱싱됩니다.

---

## 지원 문서 포맷

| 포맷 | 파서 모듈 | 구조 추출 방식 | 주요 방어/기능 |
| :---: | :--- | :--- | :--- |
| `PDF` | `PdfParser` | 페이지별 텍스트 추출 (`page_number` 보존) | 빈 페이지·페이지별 디코딩 오류 격리 |
| `DOCX` | `DocxParser` | XML Body 순서대로 Heading 1~3 및 표(`컬럼: 값`) 교차 추출 | 손상된/빈 `.docx` 예외 방어 |
| `XLSX` | `XlsxParser` | 시트 이름 → `section_title`, 시트 순번 → `page_number` | `data_only=True`, `MAX_XLSX_ROWS` 상한, Chart.js 지표 대시보드 |
| `MD` | `MarkdownParser` | `#`~`###` 헤딩 스택 2단계 브레드크럼 추출 | UTF-8 / CP949 다중 인코딩 자동 디코딩 |
| `TXT` | `TxtParser` | 본문 정규화 및 문단·문장 경계 청킹 | null 문자 제거, NFC 정규화 |

---

## 📸 Screenshots

| 라이트 모드 | 다크 모드 |
| :---: | :---: |
| ![DocuLens Light Mode](docs/images/doculens-light.png) | ![DocuLens Dark Mode](docs/images/doculens-dark.png) |
| 라이트 모드 — 멀티포맷 필터 칩, 인라인 `[1]` 요약, `<mark>` 하이라이트 및 5점 피드백 반영 | 다크 모드 — PDF 확장자 필터, 영문 검색 및 문맥 확장 뷰 |

---

## 아키텍처

![DocuLens Architecture](docs/images/architecture.png)

> 상세 청킹 전략, 하이브리드 수식, 피드백 리랭킹 및 보안 모델은 [ARCHITECTURE.md](ARCHITECTURE.md)에 정리되어 있습니다.

---

## 설치부터 실행까지 단계별 매뉴얼

### 1. 저장소 클론

```bash
git clone https://github.com/92hoy/DocuLens.git
cd DocuLens
```

### 2. 가상환경 생성 및 활성화

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. 의존성 설치

```bash
pip install -r requirements.txt
```

### 4. 환경변수 설정

```bash
cp .env.example .env
```
> Windows PowerShell: `Copy-Item .env.example .env`

### 5. 로컬 서버 실행

```bash
uvicorn app.main:app --reload
```

- **웹 포털 UI**: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- **Swagger UI (API 문서)**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **헬스 체크**: [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health)

### 6. Docker 빌드 및 실행

```bash
docker build -t doculens:latest .
docker run --rm -p 8000:8000 -v $(pwd)/data:/app/data doculens:latest
```

### 7. 자동 테스트 실행

```bash
pytest -v
```

---

## 보안 및 환경변수 설정

`.env.example`의 주요 보안/운영 가드레일입니다.

| 환경변수 | 기본값 | 설명 |
| :--- | :--- | :--- |
| `DATABASE_URL` | `sqlite:///./data/doculens.db` | 로컬 SQLite DB 연결 경로 |
| `UPLOAD_DIR` | `data/uploads` | 업로드 파일 저장 디렉터리 |
| `MAX_UPLOAD_SIZE_MB` / `MAX_FILE_SIZE_MB` | `15` | 업로드 및 폴더 동기화 단일 파일 크기 상한 (MB) |
| `MAX_XLSX_ROWS` | `5000` | 엑셀 시트당 파싱/프로파일링 최대 행 수 상한 |
| `ALLOWED_SCAN_ROOTS` | `./sample_docs,./data` | 로컬 폴더 재귀 동기화를 허용할 루트 디렉터리(쉼표 구분) |
| `MAX_SCAN_FILES` | `200` | 단일 폴더 동기화 시 스캔할 최대 파일 개수 상한 |
| `DEFAULT_TOP_K` / `DEFAULT_ALPHA` | `5` / `0.55` | 기본 반환 청크 수 및 BM25↔TF-IDF 결합 가중치 |
| `AUTO_SEED_SAMPLE_DOCS` | `true` | 빈 DB 최초 실행 시 `sample_docs/` 6종 자동 시딩 여부 |

---

## 하이브리드 검색 & 피드백 리랭킹 원리

각 청크 $c$와 질의 $q$에 대해 후보 집합 기준 Min-Max 정규화 점수를 가중 결합한 뒤, 유사 질의(Jaccard $J \ge 0.25$)에서 수집된 별점 피드백 보정치를 안전 범위로 더해 최종 순위를 산정합니다.

$$\text{Score}(q, c) = \text{clip}\!\Big(\alpha \cdot \widehat{\text{BM25}}(q, c) + (1 - \alpha) \cdot \widehat{\text{Cosine}_{\text{TF-IDF}}}(q, c) + \Delta_{\text{fb}}(q, c),\; 0,\; 1\Big)$$

- $\Delta_{\text{fb}}(q, c) \in [-0.25, +0.25]$: 청크 단위 보정(`[-0.22, +0.22]`) + 문서 단위 보정(`[-0.08, +0.08]`)
- **적응형 추천 `alpha`**: 고평점(4~5점) 피드백의 BM25 기여 비율을 기본값(`0.55`)과 베이지안 스무딩으로 결합해 `[0.20, 0.85]` 범위 내에서 점진 보정합니다.

---

## API 엔드포인트 요약

| Method | Endpoint | 태그 | 설명 |
| :--- | :--- | :---: | :--- |
| `GET` | `/` | UI | DocuLens 엔터프라이즈 웹 포털 |
| `GET` | `/docs` | Docs | OpenAPI / Swagger UI |
| `POST` | `/api/search` | Search | 하이브리드 검색 (`file_types`, `document_ids`, `alpha`, `use_feedback_rerank`) |
| `POST` | `/api/documents/upload` | Documents | 멀티포맷(PDF·DOCX·XLSX·MD·TXT) 멀티파일 업로드 및 즉시 인덱싱 |
| `GET` | `/api/documents` | Documents | 등록된 문서 목록 및 메타데이터 조회 |
| `GET` | `/api/documents/{id}` | Documents | 단일 문서 상세 및 파싱 원문 조회 |
| `GET` | `/api/documents/{id}/chunks` | Documents | 문서 청크 분할 목록 및 문자 오프셋 조회 |
| `GET` | `/api/documents/{id}/analytics` | Documents | 엑셀(`.xlsx`) 자동 KPI·기초통계·Chart.js 데이터셋 조회 |
| `DELETE` | `/api/documents/{id}` | Documents | 문서·청크 삭제 및 검색 인덱스 즉시 재구축 |
| `POST` | `/api/feedback` | Feedback | 검색 결과 1~5점 별점 피드백 저장 및 추천 `alpha` 갱신 |
| `GET` | `/api/feedback/stats` | Feedback | 누적 피드백 수, 평균 별점, 학습된 추천 `alpha` 조회 |
| `GET` | `/api/folders` | Folders | 연동된 로컬 폴더 목록 및 `ALLOWED_SCAN_ROOTS` 조회 |
| `POST` | `/api/folders` | Folders | 로컬 폴더 등록 및 즉시 재귀 증분 동기화 |
| `POST` | `/api/folders/{id}/sync` | Folders | 등록 폴더 증분 재동기화 (SHA-256 해시 비교) |
| `DELETE` | `/api/folders/{id}` | Folders | 폴더 연동 해제 및 동기화 문서 일괄 정리 |
| `GET` | `/api/stats` | System | 총 문서/청크/검색 수, 포맷별 통계, 최근 검색어 히스토리 |
| `GET` | `/api/health` | System | 서비스 상태 확인 (컨테이너 헬스 체크용) |

---

## LLM(OpenAI/Gemini) RAG 확장 가이드

`app/services/summarizer.py`의 `BaseSummarizer` ABC를 상속해 `search_engine.set_summarizer(...)`로 교체하면 검색 파이프라인 수정 없이 생성형 RAG로 즉시 전환할 수 있습니다.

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
        # TODO: Call OpenAI / Gemini SDK with `query` and `context`
        answer = "여기에 LLM 응답과 [1], [2] 인라인 출처를 매핑합니다."
        return SummaryResult(
            text=answer,
            sentences=[SummarySentence(text=answer, citations=[h.rank for h in hits[:2]])],
            engine=self.engine_name,
        )


search_engine.set_summarizer(LLMSummarizer())
```

---

## 트러블슈팅

- **로컬 폴더 등록 시 `403 Forbidden`이 발생하는 경우**: 해당 경로가 `.env`의 `ALLOWED_SCAN_ROOTS` 내부인지, 경로에 `..` 또는 허용 루트 외부를 가리키는 심볼릭 링크가 포함되어 있지 않은지 확인하세요.
- **PDF 텍스트가 추출되지 않는 경우**: 스캔 이미지 기반 PDF는 OCR 전처리가 필요합니다.
- **샘플 문서 6종을 초기화하고 싶은 경우**: `data/doculens.db`를 삭제하고 서버를 재시작하면 자동 재시딩됩니다.
- **Windows 한글 파일명 업로드**: PowerShell 인코딩을 UTF-8(`chcp 65001`)로 설정해 사용하세요.

---

## 라이선스

이 프로젝트는 [MIT License](LICENSE)를 따릅니다.
