<div align="center">
  <img src="app/static/images/brand-mark.png" alt="DocuLens Brand Mark" width="76" />
  <h1>DocuLens v2.0</h1>
  <p>
    <strong>"외부 서버 전송 0건으로 PDF·워드·엑셀·마크다운 문서를 통합 검색하고,<br/>근거가 검증된 핵심 요약(로컬 LLM · 추출 요약)과 엑셀 자동 차트까지 제공하는 온프레미스 지식 검색 포털"</strong>
  </p>

  <p>
    <a href="https://github.com/92hoy/DocuLens/actions/workflows/ci.yml"><img src="https://github.com/92hoy/DocuLens/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+" />
    <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/Local_RAG-Ollama_Optional-111827" alt="Ollama Local RAG" />
    <img src="https://img.shields.io/badge/Tests-66%20passed-10B981?logo=pytest&logoColor=white" alt="Tests 66 passed" />
    <img src="https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white" alt="Docker ready" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT" /></a>
  </p>
</div>

<p align="center">
  <img src="docs/images/doculens-welcome.png" alt="DocuLens v2.0 Portal Welcome Hero" width="96%" />
</p>

---

## ⚡ 1분 만에 바로 실행하기

복잡한 명령어나 API 키 발급이 전혀 필요 없습니다. **Python 3.11 이상**만 있으면 아래 한 단계로 설치부터 브라우저 실행까지 자동으로 끝납니다. (외부 CDN 없이 오프라인에서도 그대로 동작합니다.)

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

## 📸 제품 화면 한눈에 보기

| 라이트 모드 (요약 배지 · 형광펜 · 5점 피드백) | 다크 모드 (PDF 영문 검색 · 전후 문맥 확장) |
| :---: | :---: |
| ![DocuLens Light Mode](docs/images/doculens-light.png) | ![DocuLens Dark Mode](docs/images/doculens-dark.png) |

| 전용 엔진 &amp; 시스템 설정 페이지 (실시간 Ollama 전환) | 📊 엑셀 자동 지표 · 차트 대시보드 (`q4_service_metrics.xlsx`) |
| :---: | :---: |
| ![DocuLens Settings Page](docs/images/doculens-settings.png) | ![DocuLens Excel Auto-Analytics Dashboard](docs/images/doculens-analytics.png) |

---

## 🏛️ 시스템 아키텍처 &amp; 사업 제안용 차별화 · 로드맵

> **제안서·보고서 활용 안내**: 아래 3종의 고해상도 다이어그램(`docs/images/`)은 슬라이드·RFP·내부 품의서에 그대로 삽입할 수 있도록 **2x 해상도**로 제작되었습니다.

### 1) 전체 시스템 아키텍처

![DocuLens v2.0 전체 시스템 아키텍처](docs/images/architecture.png)

### 2) 경쟁 대안 대비 차별화 &amp; 4단계 고도화 로드맵

![DocuLens 사업 제안용 경쟁 차별화 비교 및 로드맵](docs/images/differentiation-roadmap.png)

#### 경쟁 대안 대비 핵심 차별화 요약

| 비교 축 | 클라우드 AI 챗봇 | OS / NAS 파일 검색 | 대형 엔터프라이즈 RAG | **DocuLens v2.0** |
| :--- | :---: | :---: | :---: | :--- |
| **데이터 주권 · 보안** | 외부 업로드 필요 | 로컬 보관 | 사내망 구축 가능 | **100% 온프레미스 · 외부 전송 0건** |
| **도입 비용 · 설치** | 인당 구독료 지속 | 무료 (기능 한계) | 수천만 원 · 장기 구축 | **API 비용 0원 · 1분 원클릭 실행** |
| **환각 방어 · 출처** | 가짜 출처 위험 | 요약 · 인용 없음 | 별도 검증 개발 필요 | **인용 검증 게이트 + 추출 자동 폴백** |
| **멀티포맷 · 엑셀 분석** | 수동 업로드 제한 | 표·차트 분석 불가 | 별도 커스터마이징 | **5종 파싱 + KPI · 차트 자동 생성** |
| **현업 피드백 학습** | 조직 반영 어려움 | 학습 기능 없음 | 별도 튜닝 비용 | **1~5점 별점 즉시 리랭킹 · α 학습** |

#### 단계별 도입 · 고도화 로드맵 프레임워크

| 단계 | 상태 | 핵심 추진 내용 | 기대 효과 |
| :--- | :---: | :--- | :--- |
| **Phase 01 · 로컬 검색 MVP** | ✅ 완료 | 5종 문서 통합 파싱, BM25+TF-IDF 하이브리드 검색, XSS 이중 방어 하이라이트, 원클릭 실행기 | 부서 내 문서 탐색 시간 대폭 단축 |
| **Phase 02 · 로컬 LLM RAG &amp; 분석** | 🔵 현재 | Ollama 연동, JSON 스키마 강제 출력, 인용 검증 게이트/자동 폴백, 엑셀 자동 차트, 웹 **엔진 &amp; 설정 페이지**, 평가 스크립트 | 환각 리스크 없는 생성형 요약 전환 및 업무 지표 즉시 시각화 |
| **Phase 03 · 팀 협업 · 검색 고도화** | ⏳ 단기 | Dense Embedding + RRF 3중 하이브리드, HWP/HWPX/PPTX/OCR 확장, PostgreSQL/pgvector, RBAC 권한 관리 | 전사 지식 자산 표준화 및 검색 정확도 극대화 |
| **Phase 04 · 전사 AI 지식 허브** | 🎯 중장기 | SSO(OAuth2/SAML)·감사 로그, Slack/MS Teams 연동, 다중 모델 라우팅(Ollama/vLLM/API), 문서 만료 알림 | 보안 규제 대응형 전사 AI 업무 코파일럿 완성 |

---

## 🤖 로컬 LLM(Ollama) 근거 검증 RAG 모드

기본값은 모델 설치가 필요 없는 **추출 요약(`extractive`)** 모드이므로 누구나 즉시 실행할 수 있습니다. 자연스러운 한국어 생성형 요약이 필요하다면 **Ollama**를 연결해 외부 API 비용 없이 로컬 RAG 모드로 확장할 수 있습니다.

![DocuLens 로컬 LLM 근거 검증 및 자동 폴백 파이프라인](docs/images/rag-verification-pipeline.png)

### 4단계 활성화 방법

1. **Ollama 설치**: [ollama.com](https://ollama.com)에서 OS에 맞는 설치 파일을 실행합니다.
2. **한국어 지원 소형 모델 다운로드**:
   ```bash
   ollama pull qwen2.5:3b
   ```
3. **모드 전환** (둘 중 편한 방법 선택):
   - **웹 화면에서 즉시 전환**: 상단 메뉴 **`엔진 & 설정`** → **`로컬 LLM · Ollama RAG`** 선택 → **`설정 적용 및 연결 테스트`** 클릭
   - **`.env` 파일로 영구 설정**:
     ```env
     LLM_PROVIDER=ollama
     OLLAMA_BASE_URL=http://localhost:11434
     OLLAMA_MODEL=qwen2.5:3b
     ```
4. **연결 상태 확인**: [http://127.0.0.1:8000/api/health](http://127.0.0.1:8000/api/health)에서 `"llm_provider": "ollama"`, `"ollama_status": "ok"`를 확인하세요.

### 환각(Hallucination) 방지 원칙 &amp; 평가 리포트

- **구조화 출력 강제**: Ollama `/api/chat` 호출 시 `stream=false`와 JSON Schema(`{"grounded", "sentences": [{"text", "citations"}]}`)를 지정합니다.
- **순수 함수 검증 게이트**: 인용 번호가 없거나 실제 검색 결과 `rank` 범위를 벗어난 문장은 **즉시 제거**합니다.
- **무중단 자동 폴백**: 남은 유효 문장이 0개이거나 타임아웃·연결 실패·JSON 오류가 발생하면 `ExtractiveSummarizer`로 자동 전환하고 `engine` 필드와 UI 배지(`추출 요약 · 자동 폴백`)에 사유를 표시합니다.
- **비차단 동시성**: LLM HTTP 호출은 검색 인덱스 `RLock` 밖에서 실행되며, `/api/health`는 `1.5s` 타임아웃 + `15s` TTL 캐시를 적용합니다.
- **벤치마크 &amp; 평가**: `sample_docs/` 10문항 평가 스크립트와 리포트는 [docs/EVAL.md](docs/EVAL.md) 및 [scripts/eval_summarizers.py](scripts/eval_summarizers.py)에서 확인하세요.

```bash
.venv/bin/python scripts/eval_summarizers.py --provider both --model qwen2.5:3b --write-md docs/EVAL.md
```

---

## 💡 실제 사용 예시 &amp; 핵심 기능

| 기능 | 무엇을 해주나요? | 이런 분께 좋아요 |
| :--- | :--- | :--- |
| **원클릭 실행기** | `start.sh` / `start.bat` 실행만으로 설치·브라우저 오픈까지 자동 처리 | 터미널이 낯선 비개발자 · HR · 운영팀 |
| **5종 문서 통합 검색** | PDF(암호 격리) · DOCX(표 포함) · XLSX(멀티시트) · MD · TXT 동시 검색 | 여러 형식의 업무 문서를 다루는 모든 팀 |
| **근거 요약 &amp; 형광펜** | 추출 요약 / 로컬 LLM 전환 + `[1]` 출처 점프 + `<mark>` 하이라이트 | 보고서·규정에서 정확한 근거를 찾아야 하는 분 |
| **전용 엔진 &amp; 설정 화면** | 서버 재시작 없이 요약 엔진 전환, 보안 가드레일·학습 통계 한눈에 확인 | 로컬 LLM을 손쉽게 켜고 끄고 싶은 운영자 |
| **📊 엑셀 자동 차트** | 제목줄 아래 헤더 자동 탐지 → KPI · 통계표 · Chart.js 그래프 생성 | 매출·예산·실적 엑셀을 자주 보는 기획/영업팀 |
| **⭐ 별점 학습 랭킹** | 1~5점 평가로 다음 비슷한 검색의 순위와 단어/문맥 비율 자동 개선 | 자주 찾는 핵심 문서를 빠르게 띄우고 싶은 분 |
| **안전한 폴더 동기화** | `ALLOWED_SCAN_ROOTS` 내부 폴더만 재귀 스캔, 경로 이탈·링크 탈출 차단 | 보안이 중요한 사내 로컬 환경 사용자 |

---

## 🛠️ 개발자용 아키텍처 · API · 설정 명세

<details>
<summary>📂 파서 레지스트리, 환경변수, API 엔드포인트, 폴더 구조, 트러블슈팅 펼치기</summary>

<br/>

> 청킹 전략, BM25+TF-IDF 결합 수식, 피드백 리랭킹 수학적 모델, 로컬 LLM 근거 검증 로직, 보안 가드레일 상세는 [ARCHITECTURE.md](ARCHITECTURE.md)를 참고하세요.

### 지원 포맷 및 파서 레지스트리

| 포맷 | 파서 | 핵심 동작 |
| :---: | :--- | :--- |
| `PDF` | `PdfParser` | `pypdf` 페이지별 추출 (`page_number` 보존, 오류 페이지 격리, 암호 PDF 안내 후 제외) |
| `DOCX` | `DocxParser` | XML 본문 순서대로 `Heading 1~3` 및 표(`컬럼: 값`) 교차 추출 |
| `XLSX` | `XlsxParser` | `data_only=True`, 시트명→`section_title`, 제목줄 아래 헤더 자동 탐지, `MAX_XLSX_ROWS` 상한 |
| `MD` | `MarkdownParser` | `#`~`###` 2단계 브레드크럼 섹션 추출 |
| `TXT` | `TxtParser` | UTF-8 / CP949 / EUC-KR 자동 디코딩 |

### 주요 환경변수 및 보안 설정 (`.env.example`)

| 환경변수 | 기본값 | 설명 |
| :--- | :--- | :--- |
| `LLM_PROVIDER` | `extractive` | 요약 엔진 선택 (`extractive` \| `ollama`) |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | 로컬 Ollama 서버 URL (`http`/`https` 검증) |
| `OLLAMA_MODEL` | `qwen2.5:3b` | 사용할 Ollama 모델명 |
| `OLLAMA_TIMEOUT_SECONDS` | `30` | LLM 요약 요청 타임아웃 (초) |
| `OLLAMA_HEALTH_TIMEOUT_SECONDS` | `1.5` | `/api/health` Ollama 프로브 타임아웃 (초) |
| `LLM_MAX_HITS` / `LLM_MAX_CONTEXT_CHARS` | `5` / `4000` | LLM 프롬프트에 전달할 최대 근거 수 및 글자 수 상한 |
| `DATABASE_URL` | `sqlite:///./data/doculens.db` | 로컬 SQLite DB 경로 |
| `MAX_UPLOAD_SIZE_MB` / `MAX_FILE_SIZE_MB` | `15` | 업로드·폴더 스캔 단일 파일 크기 상한 (MB) |
| `MAX_XLSX_ROWS` | `5000` | 엑셀 시트당 파싱·프로파일링 최대 행 수 |
| `ALLOWED_SCAN_ROOTS` | `./sample_docs,./data` | 로컬 폴더 동기화를 허용할 루트 디렉터리(쉼표 구분) |
| `MAX_SCAN_FILES` | `200` | 단일 폴더 동기화 최대 스캔 파일 수 |
| `ALLOWED_ORIGINS` | (비어 있음) | 쓰기 요청을 추가로 허용할 출처(쉼표 구분) |
| `DEFAULT_TOP_K` / `DEFAULT_ALPHA` | `5` / `0.55` | 기본 반환 문서 조각 수 및 단어↔문맥 가중치 |
| `AUTO_SEED_SAMPLE_DOCS` | `true` | 빈 DB 최초 기동 시 샘플 문서 6종 자동 시딩 |

### API 엔드포인트 요약

| Method | Endpoint | 태그 | 설명 |
| :--- | :--- | :---: | :--- |
| `GET` | `/` | UI | DocuLens 웹 포털 (검색 &amp; 엔진/설정 뷰) |
| `GET` | `/docs` | Docs | OpenAPI / Swagger UI (로컬 번들 자산) |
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
| `GET` | `/api/health` | System | 서비스 상태, 활성 요약 엔진(`summary_engine`), Ollama 연결 상태(`ollama_status`) |
| `GET` | `/api/settings` | System | 런타임 요약 엔진 및 보안/파싱 설정 조회 |
| `POST` | `/api/settings/summarizer` | System | 요약 엔진 실시간 전환 (SSRF 호스트 가드 포함) |

### 폴더 구조

```text
DocuLens/
├── start.sh                    # macOS / Linux 원클릭 실행 스크립트
├── start.bat                   # Windows 원클릭 실행 스크립트 (더블클릭)
├── app/
│   ├── api/                    # FastAPI 라우터 (documents, search, feedback, folders)
│   ├── core/config.py          # Pydantic Settings 보안·Ollama·환경변수 설정
│   ├── db/database.py          # SQLAlchemy 2.0 엔진 & 안전한 컬럼 마이그레이션
│   ├── models/models.py        # Document, Chunk, SearchLog, SearchFeedback, WatchedFolder
│   ├── schemas/schemas.py      # Pydantic v2 요청·응답 스키마
│   ├── services/
│   │   ├── parsers/            # BaseParser 전략 레지스트리 (PDF/DOCX/XLSX/MD/TXT)
│   │   ├── ingestion.py        # 공통 문서 저장·청크 교체 헬퍼
│   │   ├── chunker.py          # 문단·문장 경계 보존 청커
│   │   ├── search_engine.py    # BM25 + TF-IDF 하이브리드 검색 엔진 (Lock-Free 요약)
│   │   ├── excel_analytics.py  # 엑셀 자동 지표 프로파일링 엔진
│   │   ├── feedback_ranker.py  # 별점(1~5점) 리랭킹 & 적응형 alpha 학습기
│   │   ├── folder_sync.py      # 보안 검증 + 재귀 SHA-256 증분 동기화
│   │   ├── highlighter.py      # XSS 안전 <mark> 하이라이터
│   │   ├── summarizer.py       # BaseSummarizer ABC, ExtractiveSummarizer, build_summarizer
│   │   └── ollama_summarizer.py# Ollama JSON 스키마 RAG, 순수 인용 검증, 자동 폴백
│   ├── static/
│   │   ├── images/             # 커스텀 브랜드 마크 & 웰컴 히어로 아트워크
│   │   ├── vendor/             # 오프라인 번들 (Tailwind, Chart.js, Swagger UI, 폰트)
│   │   └── *.js, styles.css    # 포털 UI, 설정 뷰, 엑셀 차트, 폴더 연동, 툴팁
│   └── templates/index.html    # 상단 네비바 · 검색 · 설정 · 푸터 통합 템플릿
├── scripts/
│   ├── eval_summarizers.py     # extractive vs ollama 10문항 평가 스크립트
│   └── generate_sample_*.py    # 샘플 PDF/Office 문서 생성기
├── sample_docs/                # 샘플 문서 6종 (MD 3, PDF 1, DOCX 1, XLSX 1)
├── docs/
│   ├── EVAL.md                 # 요약 엔진 벤치마크 리포트 및 로컬 측정 가이드
│   └── images/                 # 제안서용 아키텍처·로드맵·RAG 다이어그램 및 UI 스크린샷
├── tests/                      # pytest 자동 테스트 (66개, CI 통과)
├── Dockerfile
├── ARCHITECTURE.md
└── LICENSE
```

### 트러블슈팅

- **Windows에서 Python이 없다고 나올 때**: [python.org](https://www.python.org/downloads/)에서 Python 3.11+ 설치 시 **"Add Python to PATH"** 옵션을 꼭 체크하세요.
- **macOS에서 `./start.sh` 권한 오류**: `chmod +x start.sh` 후 다시 `./start.sh`를 실행하세요.
- **Ollama 연결이 `unreachable`로 표시될 때**: `ollama serve` 실행 여부와 `ollama pull qwen2.5:3b` 완료 여부를 확인하세요. 미연결 상태에서도 검색 시 자동으로 **추출 요약**으로 폴백됩니다.
- **웹 설정 페이지에서 외부 Ollama URL 저장이 `400`으로 거부될 때**: SSRF 방지를 위해 웹 UI에서는 `localhost`/`127.0.0.1` 또는 `.env`의 `OLLAMA_BASE_URL` 호스트만 허용됩니다.
- **폴더 연결 시 `403` 오류가 날 때**: `.env`의 `ALLOWED_SCAN_ROOTS` 안에 있는 경로인지, 경로에 `..`나 외부 심볼릭 링크가 없는지 확인하세요.
- **샘플 문서를 처음 상태로 되돌리고 싶을 때**: `data/doculens.db`를 삭제하고 다시 실행하면 6종 샘플 문서가 자동 복구됩니다.

</details>

---

## 라이선스

이 프로젝트는 [MIT License](LICENSE)를 따릅니다.
