# DocuLens

> 외부 API 키 없이 100% 로컬에서 동작하는 **문서(PDF·Markdown·TXT) 지식 검색 & 출처 하이라이트 웹앱**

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
2. [📸 Screenshots](#-screenshots)
3. [아키텍처 & 폴더 구조](#아키텍처--폴더-구조)
4. [설치부터 실행까지 단계별 매뉴얼](#설치부터-실행까지-단계별-매뉴얼)
5. [하이브리드 검색 스코어링 원리](#하이브리드-검색-스코어링-원리)
6. [API 엔드포인트 요약](#api-엔드포인트-요약)
7. [LLM(OpenAI/Gemini) RAG 확장 가이드](#llmopenaigemini-rag-확장-가이드)
8. [트러블슈팅](#트러블슈팅)

---

## 프로젝트 소개 & 핵심 기능

**DocuLens**는 사내 운영 매뉴얼, 장애 대응 플레이북, 보안 정책서, SLA 핸드북 같은 로컬 문서를 빠르게 색인하고 **근거 기반 요약 + 출처 하이라이트**로 즉시 찾아볼 수 있는 엔터프라이즈 지식 검색 포털입니다.

수 GB의 임베딩 모델 다운로드나 외부 LLM API 키 없이도 **한국어·영어 혼합 질의에서 높은 재현율과 정밀도**를 발휘하도록 설계되었습니다.

- **100% 로컬 문서 파싱 & 스마트 청킹**: `.pdf` (`pypdf` 페이지별 추출), `.md` (`#`/`##` 헤딩 기반 섹션 경로 추출), `.txt`를 문단·문장 경계를 보존하며 `chunk_size` / `overlap` / 문자 오프셋과 함께 분할합니다.
- **한·영 하이브리드 검색 엔진 (`BM25 + TF-IDF Cosine`)**: `rank-bm25`(공백 + 2-gram 복합 토크나이저)와 `scikit-learn`(`char_wb` 2~4-gram)을 Min-Max 정규화 후 가중 결합(`alpha * bm25 + (1 - alpha) * tfidf`)합니다.
- **XSS-안전 출처 하이라이트 & 근거 기반 핵심 요약**: 모든 원본 텍스트를 HTML 이스케이프한 뒤 일치 구간만 `<mark>` 태그로 감싸며, 프런트엔드에서도 `setHTML` / DOM Allowlist로 이중 방어합니다. 상위 청크에서 인라인 `[1]`, `[2]` 출처 번호가 붙은 핵심 요약을 자동 생성합니다.
- **클린 엔터프라이즈 포털 UI**: 라이트 모드 기본 + 다크 모드 토글(`localStorage` 저장), 드래그&드롭 멀티파일 업로드, 문서 체크박스 필터링, 검색 설정 팝오버(`top_k`, `alpha`), 전후 문맥 펼치기, 원문 전체 보기 모달, 단축키(`/` 또는 `Cmd/Ctrl+K`)를 지원합니다.
- **초기 샘플 문서 4종 자동 시딩**: 최초 실행 직후 한국어 Markdown 3종(`onboarding_guide.md`, `incident_response_playbook.md`, `security_deployment_policy.md`)과 3페이지 영문 PDF 핸드북(`platform_sla_handbook.pdf`)이 자동으로 인덱싱됩니다.

---

## 📸 Screenshots

| 라이트 모드 | 다크 모드 |
| :---: | :---: |
| ![DocuLens Light Mode](docs/images/doculens-light.png) | ![DocuLens Dark Mode](docs/images/doculens-dark.png) |
| 라이트 모드 — 하이브리드 검색, 인라인 `[1]` 요약 및 `<mark>` 출처 하이라이트 | 다크 모드 — PDF/영문 검색 및 문맥 확장 뷰 |

---

## 아키텍처 & 폴더 구조

```mermaid
flowchart LR
    A[PDF / MD / TXT 업로드] --> B[Parser<br/>페이지·헤딩 섹션 추출]
    B --> C[Smart Chunker<br/>문단·문장 경계 + Overlap]
    C --> D[(SQLite ORM<br/>Document · Chunk)]
    D --> E[BM25Okapi<br/>단어 + 2-gram]
    D --> F[TF-IDF Vectorizer<br/>char_wb 2~4-gram]
    Q[사용자 질의 + 필터 + alpha] --> E
    Q --> F
    E --> G[Min-Max 정규화 &<br/>하이브리드 가중 결합]
    F --> G
    G --> H[XSS-Safe Highlighter<br/>&lt;mark&gt; 하이라이트]
    G --> I[BaseSummarizer<br/>Extractive / LLM 확장]
    H --> J[웹 포털 UI / REST API]
    I --> J
```

```text
DocuLens/
├── app/
│   ├── api/
│   │   ├── documents.py          # 업로드·목록·상세·청크·삭제 API
│   │   └── search.py             # 하이브리드 검색·통계·헬스 체크 API
│   ├── core/
│   │   └── config.py             # Pydantic Settings 환경변수 관리
│   ├── db/
│   │   └── database.py           # SQLAlchemy 2.0 SQLite 엔진·세션
│   ├── models/
│   │   └── models.py             # Document, Chunk, SearchLog ORM 모델
│   ├── schemas/
│   │   └── schemas.py            # Pydantic v2 요청/응답 스키마
│   ├── services/
│   │   ├── parser.py             # PDF / Markdown / TXT 파서
│   │   ├── chunker.py            # 경계 보존 + 오프셋 추적 청커
│   │   ├── highlighter.py        # 한국어 조사 제거 + XSS 안전 하이라이터
│   │   ├── summarizer.py         # BaseSummarizer ABC & ExtractiveSummarizer
│   │   ├── search_engine.py      # BM25 + TF-IDF 하이브리드 검색 엔진
│   │   └── seeder.py             # 초기 샘플 문서 자동 시더
│   ├── static/
│   │   ├── app.js                # UI 인터랙션 & 방어적 DOM 렌더링
│   │   └── styles.css            # 테마 토큰·하이라이트·팝오버/모달 스타일
│   ├── templates/
│   │   └── index.html            # Tailwind CDN 엔터프라이즈 지식 포털
│   └── main.py                   # FastAPI 앱 엔트리포인트
├── sample_docs/
│   ├── onboarding_guide.md
│   ├── incident_response_playbook.md
│   ├── security_deployment_policy.md
│   └── platform_sla_handbook.pdf
├── scripts/
│   └── generate_sample_pdf.py    # 시연용 3페이지 PDF 생성 스크립트
├── tests/
│   ├── conftest.py
│   ├── test_parser_chunker.py
│   ├── test_search_engine.py
│   └── test_api.py
├── data/uploads/.gitkeep
├── Dockerfile
├── requirements.txt
├── .env.example
├── .gitignore
├── ARCHITECTURE.md
├── LICENSE
└── README.md
```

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

로컬 모드는 별도의 API 키 없이 기본 설정 그대로 동작합니다.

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

## 하이브리드 검색 스코어링 원리

각 청크 $c$와 질의 $q$에 대해 두 검색 신호를 독립적으로 계산하고 후보 집합 기준 Min-Max 정규화한 뒤 선형 결합합니다.

$$\text{Score}(q, c) = \alpha \cdot \widehat{\text{BM25}}(q, c) + (1 - \alpha) \cdot \widehat{\text{Cosine}_{\text{TF-IDF}}}(q, c)$$

- **BM25Okapi (`alpha` 가중치)**: NFKC 정규화 소문자 단어 토큰 + 2글자 이상의 문자 2-gram을 결합하여 한국어 복합어와 조사 부착 질의에도 강한 키워드 매칭을 제공합니다.
- **TF-IDF 코사인 유사도 (`1 - alpha` 가중치)**: `analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True` 설정으로 오탈자·부분 일치·한영 혼용 표현에 강건한 문맥 유사도를 제공합니다.
- **기본값**: `alpha = 0.55` (UI 상단 설정 팝오버에서 `0.0` ~ `1.0` 실시간 조절 가능).

더 자세한 설계 의도와 수식은 [ARCHITECTURE.md](ARCHITECTURE.md)를 참고하세요.

---

## API 엔드포인트 요약

| Method | Endpoint | 설명 |
| :--- | :--- | :--- |
| `GET` | `/` | DocuLens 웹 포털 UI |
| `GET` | `/docs` | OpenAPI / Swagger UI |
| `POST` | `/api/documents/upload` | PDF·MD·TXT 멀티파일 업로드 및 즉시 파싱·청킹·인덱싱 |
| `GET` | `/api/documents` | 등록된 문서 목록 및 메타데이터 조회 |
| `GET` | `/api/documents/{id}` | 단일 문서 상세 정보 및 파싱 원문 조회 |
| `GET` | `/api/documents/{id}/chunks` | 문서의 청크 분할 목록 및 오프셋 메타데이터 조회 |
| `DELETE` | `/api/documents/{id}` | 문서·청크 삭제 및 검색 인덱스 즉시 재구축 |
| `POST` | `/api/search` | 하이브리드 검색 (`query`, `top_k`, `document_ids`, `alpha`) |
| `GET` | `/api/stats` | 총 문서/청크/검색 수, 포맷별 통계, 최근 검색어 히스토리 |
| `GET` | `/api/health` | 서비스 상태 확인 (컨테이너 헬스 체크용) |

---

## LLM(OpenAI/Gemini) RAG 확장 가이드

`app/services/summarizer.py`의 추상 클래스 `BaseSummarizer`만 구현하고 `search_engine.set_summarizer(...)`로 교체하면 **검색 파이프라인 수정 없이 즉시 생성형 RAG**로 업그레이드할 수 있습니다.

```python
from app.schemas.schemas import SummaryResult, SummarySentence
from app.services.search_engine import search_engine
from app.services.summarizer import BaseSummarizer, HitForSummary


class LLMSummarizer(BaseSummarizer):
    engine_name = "llm-rag-v1"

    def summarize(self, query: str, hits: list[HitForSummary]) -> SummaryResult:
        context = "\n\n".join(
            f"[{h.rank}] {h.filename} ({h.section_title}):\n{h.content}"
            for h in hits
        )
        # TODO: Call OpenAI / Gemini SDK with `query` and `context`
        answer = "여기에 LLM 응답과 [1], [2] 인라인 출처를 매핑합니다."
        return SummaryResult(
            text=answer,
            sentences=[SummarySentence(text=answer, citations=[h.rank for h in hits[:2]])],
            engine=self.engine_name,
        )


# app/main.py lifespan 등에서 주입
search_engine.set_summarizer(LLMSummarizer())
```

---

## 트러블슈팅

- **PDF에서 텍스트가 추출되지 않는 경우**: 스캔된 이미지 기반 PDF는 `pypdf`만으로 텍스트를 읽을 수 없습니다. Tesseract OCR 등 OCR 전처리를 추가한 뒤 다시 업로드하세요.
- **포트 `8000` 충돌 오류**: `uvicorn app.main:app --reload --port 8001`처럼 다른 포트를 지정해 실행하세요.
- **샘플 문서 초기화가 필요한 경우**: `data/doculens.db`를 삭제하고 서버를 재시작하면 `sample_docs/`의 4종 문서가 자동으로 다시 시딩됩니다.
- **Windows에서 한글 파일명 업로드 시 오류**: PowerShell 터미널 인코딩을 UTF-8(`chcp 65001`)로 설정해 사용하세요.

---

## 라이선스

이 프로젝트는 [MIT License](LICENSE)를 따릅니다.
